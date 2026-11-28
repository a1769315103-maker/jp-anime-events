# -*- coding: utf-8 -*-
"""日本活动数据源适配器包（全量日历 + 票务主站 + 动漫/声优/展示会媒体矩阵）。"""

from adapters.anime_eiga import AnimeHackAdapter
from adapters.animatetimes import AnimeNewsRssAdapter
from adapters.collabo_cafe import CollaboCafeAdapter
from adapters.eventernote import EventernoteAdapter
from adapters.pia_anime import PiaAnimeAdapter
from adapters.spice import SpiceAdapter

ALL_ADAPTERS = [
    AnimeHackAdapter,
    PiaAnimeAdapter,
    SpiceAdapter,
    CollaboCafeAdapter,
    AnimeNewsRssAdapter,
    EventernoteAdapter,
]
