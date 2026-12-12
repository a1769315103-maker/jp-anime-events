# -*- coding: utf-8 -*-
"""日本活动・映画・フィギュア・グッズ数据源适配器包（10大适配器，覆盖23个日本合规公开源，已下线コラボカフェ・ピロト・ゲーマーズ）。"""

from adapters.amiami_news import AmiamiNewsAdapter
from adapters.anime_eiga import AnimeHackAdapter
from adapters.anime_movies import AnimeMovieAdapter
from adapters.animatetimes import AnimeNewsRssAdapter
from adapters.eventernote import EventernoteAdapter
from adapters.figures import FigureAdapter
from adapters.gengaten import GengatenAdapter
from adapters.medicos import MedicosAdapter
from adapters.pia_anime import PiaAnimeAdapter
from adapters.spice import SpiceAdapter

ALL_ADAPTERS = [
    AnimeHackAdapter,
    AnimeMovieAdapter,
    PiaAnimeAdapter,
    SpiceAdapter,
    GengatenAdapter,
    AnimeNewsRssAdapter,
    AmiamiNewsAdapter,
    MedicosAdapter,
    EventernoteAdapter,
    FigureAdapter,
]
