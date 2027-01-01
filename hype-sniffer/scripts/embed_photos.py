#!/usr/bin/env python3
"""Build product photos into a HypeSniffer card page, so they show without a tap.

Usage: python3 embed_photos.py page.html
Each <a class="photo" href="https://..."> gets its picture stored inside the page.
A photo that cannot be fetched stays a link. Standard library only.
"""
import base64
import html
import ipaddress
import re
import socket
import sys
import urllib.parse
import urllib.request

LIMIT = 3000000  # bytes per photo; the whole page must stay publishable
PHOTO = re.compile(r'<a class="photo" href="([^"]*)"([^>]*)>(.*?)</a>', re.S)
TITLE = re.compile(r"<h3>(.*?)</h3>", re.S)


def public(url):
    """Only https addresses on the public internet; the address came from a web page."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("not an https address")
    for found in socket.getaddrinfo(parts.hostname, 443):
        if not ipaddress.ip_address(found[4][0].split("%")[0]).is_global:
            raise ValueError("not a public address")
    return url


class Checked(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    request = urllib.request.Request(public(url), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.build_opener(Checked).open(request, timeout=20) as answer:
        return answer.read(LIMIT + 1)


def kind(data):
    """The picture type from the file's first bytes, never from what the site claims."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def embed(page, get=fetch):
    """Returns the new page and one (address, problem or None) per photo box."""
    results = []

    def swap(match):
        url = html.unescape(match.group(1))
        try:
            data = get(url)
            if len(data) > LIMIT:
                raise ValueError("over %d bytes" % LIMIT)
            if not kind(data):
                raise ValueError("not a picture")
        except (OSError, ValueError) as error:
            results.append((url, str(error)))
            return match.group(0)
        results.append((url, None))
        title = TITLE.search(page, match.end())
        name = re.sub(r"<[^>]+>", "", title.group(1)).strip() if title else "Product photo"
        return (
            '<a class="photo" style="aspect-ratio:4/3;padding:0;overflow:hidden;background:#fff" '
            'href="%s"%s><img style="width:100%%;height:100%%;object-fit:contain" alt="%s" '
            'src="data:image/%s;base64,%s"></a>'
            % (match.group(1), match.group(2), name.replace('"', "&quot;"), kind(data),
               base64.b64encode(data).decode("ascii")))

    return PHOTO.sub(swap, page), results


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as handle:
        page, results = embed(handle.read())
    with open(argv[1], "w", encoding="utf-8") as handle:
        handle.write(page)
    for url, problem in results:
        print("%s: %s" % ("FAILED (%s)" % problem if problem else "embedded", url))
    done = sum(1 for _, problem in results if not problem)
    print("%d of %d photos built into the page." % (done, len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
