# -*- coding: utf-8 -*-
"""日本活动・映画・フィギュア数据源适配器包（11大适配器，覆盖21个日本合规公开源）。"""

from adapters.anime_eiga import AnimeHackAdapter
from adapters.anime_movies import AnimeMovieAdapter
from adapters.animatetimes import AnimeNewsRssAdapter
from adapters.collabo_cafe import CollaboCafeAdapter
from adapters.eventernote import EventernoteAdapter
from adapters.figures import FigureAdapter
from adapters.gamers import GamersAdapter
from adapters.gengaten import GengatenAdapter
from adapters.pia_anime import PiaAnimeAdapter
from adapters.piroto import PirotoAdapter
from adapters.spice import SpiceAdapter

ALL_ADAPTERS = [
    AnimeHackAdapter,
    AnimeMovieAdapter,
    PiaAnimeAdapter,
    SpiceAdapter,
    CollaboCafeAdapter,
    GengatenAdapter,
    GamersAdapter,
    PirotoAdapter,
    AnimeNewsRssAdapter,
    EventernoteAdapter,
    FigureAdapter,
]
