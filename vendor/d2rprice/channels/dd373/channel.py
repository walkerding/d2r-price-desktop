# -*- coding: utf-8 -*-
"""DD373 渠道适配：Query → URL → 抓 → 解析 → warning 判定。

URL 知识全在 `urls.py`；HTML 知识全在 `parser.py`；这里只做编排。
"""
from __future__ import annotations

import time
from dataclasses import replace

from d2rprice import catalog, domain
from d2rprice.channels.dd373 import parser
from d2rprice.channels.dd373.urls import build_list_url
from d2rprice.fetch import FetchError, Fetcher
from d2rprice.models import (
    CatalogBundle,
    ChannelError,
    HarvestResult,
    Query,
    QueryResult,
    SearchReport,
    SearchSpec,
    ValueSearchResult,
)


class Dd373Channel:
    name = "dd373"

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher

    def query(self, query: Query) -> QueryResult:
        started = time.monotonic()

        url = build_list_url(query)
        html, from_cache = self._fetch(url)
        items = parser.parse_listings(html)
        state = parser.parse_page_state(html)
        relaxed = False

        # 关键词 0 结果时放宽重试一次（只一次，不递归）。
        # 站点分不清「关键词太严」和「真的没人卖」，所以这一步是必要的；
        # 但**只在站点明确说了「没结果」时才试** —— 不认识的页面（改版 / 新风控页）
        # 属于 spec §9 的「不重试、不轮询」，多打一次只会白增加被限流的风险。
        # 单个词没有可放宽的余地，就保持原样，让用户看到「真的没货」。
        if (not items and query.kind == "keyword"
                and not state.looks_like_captcha
                and domain.is_recognised_empty(state)):
            looser = domain.relax_keyword(query.keyword or "")
            if looser:
                relaxed_url = build_list_url(replace(query, keyword=looser))
                html, from_cache = self._fetch(relaxed_url)
                items = parser.parse_listings(html)
                state = parser.parse_page_state(html)
                url = relaxed_url
                relaxed = True

        warning = domain.decide_warning(kind=query.kind, status=200,
                                        page_state=state, items=items, relaxed=relaxed)
        return QueryResult(
            listings=items,
            page=query.page,
            # has_more 看的是**页面给了多少商品块**，不是解析成功了多少条：
            # 否则只要有一两条字段缺失被跳过，满页 20 条就变成 19 条，「加载更多」会凭空消失。
            has_more=state.listing_count == domain.PAGE_SIZE,
            request_url=url,
            elapsed_ms=int((time.monotonic() - started) * 1000),
            from_cache=from_cache,
            warning=warning,
            total_count=parser.parse_total_count(html),
        )

    def attached_filter_options(
        self,
        query: Query,
        title: str,
    ) -> dict[str, str]:
        """Read a filter group's group/option IDs from its category page."""
        base_query = replace(
            query,
            kind="category",
            keyword=None,
            attach_property=None,
            page=1,
        )
        html, _from_cache = self._fetch(build_list_url(base_query))
        options, _group_id = parser.parse_attached_filter_options(html, title)
        return options

    def harvest(self, query: Query, max_pages: int = 5) -> HarvestResult:
        """翻多页凑「候选池」，按商品号去重；单页失败不整体失败。

        **候选池 = 子类型全量，不带关键词**（`query.keyword` 保持原样，正常情况下是 None）。
        这样安排有三个理由：① 避免「该拿哪个写法当检索词」这个无证据可依的选择；
        ② 让「绝不用数值当检索词」这条约束**结构性成立**（查询里根本没有关键字）；
        ③ 每个挂单的数值改在本地解析（见 domain.extract_affix_values），
        因为 373 的关键词是顺序敏感的多词短语匹配，用数值当检索词会系统性漏掉邻近档位。
        """
        pool: dict[str, Listing] = {}
        errors: list[ChannelError] = []
        pages_fetched = 0
        truncated = True                      # 默认「跑满页上限」；遇到短页才改成 False
        first_url = ""

        for page in range(1, max_pages + 1):
            url = build_list_url(replace(query, page=page))
            if not first_url:
                first_url = url
            try:
                html, _from_cache = self._fetch(url)
            except ChannelError as exc:
                errors.append(exc)
                continue                      # 某一页失败就跳过去，继续抓下一页
            items = parser.parse_listings(html)
            pages_fetched += 1
            for item in items:
                pool.setdefault(item.shop_number, item)
            if len(items) < domain.PAGE_SIZE:
                truncated = False             # 短页 = 最后一页，池子到此为止
                break

        return HarvestResult(listings=tuple(pool.values()), pages_fetched=pages_fetched,
                             truncated=truncated, errors=tuple(errors),
                             request_url=first_url)

    def search_values(self, query: Query,
                      specs: tuple[SearchSpec, ...]) -> ValueSearchResult:
        """按「值 × 写法」逐条搜索关键词，**跨关键词按商品号去重合并**。

        为什么每条各搜各的、而不是拼成一次组合检索：373 的多词关键词是
        **顺序敏感的多词短语匹配**（实测 `2刺客 20施法` 有结果、`20施法 2刺客` 是 0 条），
        拼起来就是在赌词序；所以每个关键词单独搜，交集/并集都在本地算。

        单个关键词失败（限流 / 网络）只记 `errors` 并继续下一个，**不整体失败**。
        """
        pool: dict[str, Listing] = {}
        reports: list[SearchReport] = []
        errors: list[ChannelError] = []

        for spec in specs:
            collected: dict[str, Listing] = {}
            total = 0
            pages = 0
            first_url = ""
            for page in range(1, spec.pages + 1):
                keyword_query = replace(query, kind="keyword",
                                        keyword=spec.keyword, page=page)
                url = build_list_url(keyword_query)
                if not first_url:
                    first_url = url
                try:
                    html, _from_cache = self._fetch(url)
                except ChannelError as exc:
                    errors.append(exc)
                    break                     # 这个词搜断了就换下一个词
                if page == 1:
                    total = parser.parse_total_count(html)
                pages += 1
                for item in parser.parse_listings(html):
                    collected.setdefault(item.shop_number, item)
                    pool.setdefault(item.shop_number, item)
            if not pages:
                continue                      # 一次都没搜成 → 只留 error
            # 搜成了但 0 条也要出报告：「站内 0 条」是写法覆盖率的诊断信号，
            # 不能和「没搜成」混为一谈（那会静默丢信息）。
            reports.append(SearchReport(spec=spec, total=total, pages=pages,
                                        listings=tuple(collected.values()),
                                        url=first_url))

        return ValueSearchResult(listings=tuple(pool.values()),
                                 reports=tuple(reports), errors=tuple(errors))

    def load_catalog(self, realm_id: str) -> CatalogBundle:
        """读 `data/dd373_catalog.json`（由 tools/refresh_dictionary.py 产出）。

        `realm_id` 目前不用（目录是全量的），留给将来按服裁剪。
        """
        return catalog.load_catalog(catalog.DEFAULT_CATALOG_PATH)

    def _fetch(self, url: str) -> tuple[str, bool]:
        try:
            result = self._fetcher.fetch(url)
        except FetchError as exc:
            raise ChannelError(code=exc.code, message=exc.message,
                               request_url=url) from exc
        return result.html, result.from_cache
