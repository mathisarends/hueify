"""Entertainment areas, and the DTLS streams that drive their lights."""

from hueify.entertainment.area import EntertainmentArea, EntertainmentAreas
from hueify.entertainment.protocol import (
    MAX_CHANNELS,
    ColorSpace,
    Frame,
    encode_frame,
    frame_length,
    to_stream_rgb,
)
from hueify.entertainment.source import FrameSource, Renderer, Tick
from hueify.entertainment.stream import (
    DEFAULT_RATE,
    MAX_RATE,
    MIN_RATE,
    EntertainmentStream,
    StreamStats,
)

__all__ = [
    "DEFAULT_RATE",
    "MAX_CHANNELS",
    "MAX_RATE",
    "MIN_RATE",
    "ColorSpace",
    "EntertainmentArea",
    "EntertainmentAreas",
    "EntertainmentStream",
    "Frame",
    "FrameSource",
    "Renderer",
    "StreamStats",
    "Tick",
    "encode_frame",
    "frame_length",
    "to_stream_rgb",
]
