# -*- coding: utf-8 -*-
"""渠道适配层。一期只有 dd373；千岛会以同样的 `Channel` 协议接进来。

上层（领域层 / Web 层）**不认识**任何渠道字面量：它们只通过 `build_channel(name, fetcher)` 拿渠道。
"""
from __future__ import annotations

from typing import Protocol

from d2rprice.fetch import Fetcher
from d2rprice.models import CatalogBundle, ChannelError, Query, QueryResult


class Channel(Protocol):
    name: str

    def query(self, query: Query) -> QueryResult:
        ...

    def load_catalog(self, realm_id: str) -> CatalogBundle:
        ...


def build_channel(name: str, fetcher: Fetcher) -> Channel:
    if name == "dd373":
        from d2rprice.channels.dd373.channel import Dd373Channel
        return Dd373Channel(fetcher)
    raise ChannelError(code="unknown_channel", message="未接入的渠道：%s" % name)
