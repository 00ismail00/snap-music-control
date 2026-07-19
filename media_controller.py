"""
media_controller.py
---------------------
Two responsibilities:
  1. Simulates Windows media key presses (Play/Pause, Next, Previous) using
     the Win32 API directly via ctypes. Works with ANY media app currently
     registered as the active media session in Windows — Spotify (Free or
     Premium), Apple Music, YouTube in a browser, VLC, etc.
  2. Reads the current track's title/artist using the WinRT
     GlobalSystemMediaTransportControlsSessionManager API (via the
     `winsdk` package) — the same system API that powers the media info
     shown in the Windows volume flyout / Now Playing widget.
"""

import asyncio
import ctypes

try:
    from winsdk.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
    )
    HAS_WINSDK = True
except ImportError:
    HAS_WINSDK = False

# Virtual key codes for media keys (Windows)
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

user32 = ctypes.windll.user32


class MediaKeyController:
    def _press_key(self, vk_code: int):
        # Key down
        user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY, 0)
        # Key up
        user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)

    def play_pause(self):
        self._press_key(VK_MEDIA_PLAY_PAUSE)
        print("⏯️  Play/Pause")

    def next_track(self):
        self._press_key(VK_MEDIA_NEXT_TRACK)
        print("⏭️  Next track")

    def previous_track(self):
        self._press_key(VK_MEDIA_PREV_TRACK)
        print("⏮️  Previous track")

    @staticmethod
    async def _get_media_info_async():
        sessions = await MediaManager.request_async()
        current_session = sessions.get_current_session()
        if current_session is None:
            return None
        info = await current_session.try_get_media_properties_async()
        if info is None:
            return None
        return {"title": info.title or "", "artist": info.artist or ""}

    def current_track_name(self) -> str:
        """
        Returns "Title — Artist" for whatever's currently playing/loaded in
        the active Windows media session, or a fallback string if nothing
        is available. Safe to call even if no app is playing anything, and
        even if the winsdk package isn't installed (returns a clear message
        instead of crashing).
        """
        if not HAS_WINSDK:
            return "(install 'winsdk' package to show track names)"

        try:
            info = asyncio.run(self._get_media_info_async())
        except Exception:
            return "(track info unavailable)"

        if not info or not info["title"]:
            return "(nothing playing)"
        if info["artist"]:
            return f"{info['title']} — {info['artist']}"
        return info["title"]
