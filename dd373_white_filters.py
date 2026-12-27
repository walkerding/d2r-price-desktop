"""Build DD373 server-side white-base filter properties."""
from __future__ import annotations

from d2rprice.models import Query


def filter_property(
    channel,
    *,
    type_id: str,
    sub_type_id: str,
    realm,
    weapon_kind: str = "",
    form: str = "",
    sockets: tuple[int, ...] | list[int] = (),
) -> str:
    """Return DD373's underscore-separated group$option property string.

    Socket filtering is only applied when exactly one socket count was chosen.
    The site's white-base socket group is single-select; multi-select socket
    requests still need local filtering.
    """
    group_query = Query(
        kind="category",
        type_id=type_id,
        sub_type_id=sub_type_id,
        realm=realm,
    )
    if not hasattr(channel, "attached_filter_options"):
        return ""

    def options_for(title: str) -> dict[str, str]:
        try:
            return channel.attached_filter_options(
                group_query,
                title,
            )
        except Exception:
            return {}

    tokens = []
    if weapon_kind:
        options = options_for("武器分类：")
        token = options.get(weapon_kind, "")
        if token:
            tokens.append(token)
    if len(tuple(sockets or ())) == 1 and int(tuple(sockets)[0]) > 0:
        socket_count = int(tuple(sockets)[0])
        options = options_for("孔数：")
        token = options.get(f"{socket_count}孔", "")
        if token:
            tokens.append(token)
    if form in {"有形", "无形"}:
        options = options_for("是否无形：")
        names=("有形","有型","非无形") if form=="有形" else ("无形","非有形","非有型")
        token = next((options[x] for x in names if options.get(x)), "")
        if token:
            tokens.append(token)
    return "_".join(tokens)
