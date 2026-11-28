# -*- coding: utf-8 -*-
"""日本活动数据源适配器包（9大适配器，覆盖11个日本权威公开源）。"""

from adapters.anime_eiga import AnimeHackAdapter
from adapters.animatetimes import AnimeNewsRssAdapter
from adapters.collabo_cafe import CollaboCafeAdapter
from adapters.eventernote import EventernoteAdapter
from adapters.gamers import GamersAdapter
from adapters.gengaten import GengatenAdapter
from adapters.pia_anime import PiaAnimeAdapter
from adapters.piroto import PirotoAdapter
from adapters.spice import SpiceAdapter

ALL_ADAPTERS = [
    AnimeHackAdapter,
    PiaAnimeAdapter,
    SpiceAdapter,
    CollaboCafeAdapter,
    GengatenAdapter,
    GamersAdapter,
    PirotoAdapter,
    AnimeNewsRssAdapter,
    EventernoteAdapter,
]
