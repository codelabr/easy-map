"""Every picture the README points at is actually in the repository.

The front page used to show a file uploaded through the GitHub comment box,
which is served from a host some networks do not reach: readers there saw a
broken image and nothing said so. The pictures now travel with the clone, and
a path that stops matching a file is the same silent failure again -- so it is
pinned here rather than left to whoever next opens the page.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

import context  # noqa: F401  (path bootstrap)

ROOT = Path(context.ENGINE).parents[2]
README = ROOT / "README.md"

#: Both ways a picture can be written on the page: an HTML ``src`` and a
#: markdown ``![alt](path)``.
SOURCES = (r'<img[^>]*\ssrc="([^"]+)"', r"!\[[^\]]*\]\(([^)\s]+)\)")


def referenced() -> list[str]:
    text = README.read_text(encoding="utf-8")
    return [m for pattern in SOURCES for m in re.findall(pattern, text)]


class TestReadmePictures(unittest.TestCase):
    def test_the_readme_still_shows_a_picture(self):
        self.assertTrue(referenced(), "the README references no picture at all; "
                                      "if the illustration was dropped on purpose, "
                                      "drop this file with it")

    def test_every_local_picture_exists(self):
        for src in referenced():
            with self.subTest(src=src):
                if src.startswith(("http://", "https://", "data:")):
                    continue
                self.assertTrue((ROOT / src).is_file(),
                                f"the README shows {src}, which is not in the repository")

    def test_no_picture_is_served_from_the_attachment_host(self):
        """An attachment URL renders for whoever pasted it and for nobody on a
        network that cannot reach that host. Commit the file instead.
        """
        for src in referenced():
            with self.subTest(src=src):
                self.assertNotIn("user-attachments", src)


if __name__ == "__main__":
    unittest.main()
