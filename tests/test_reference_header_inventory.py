"""Pure controls for exact header-only ISO BMFF inventory; no media/network."""
import time
import unittest
from unittest import mock

from evaluation import reference_derivative_diagnostic as d


def box(kind,payload=b"",extended=False):
    if extended:return (1).to_bytes(4,"big")+kind.encode()+int(16+len(payload)).to_bytes(8,"big")+payload
    return int(8+len(payload)).to_bytes(4,"big")+kind.encode()+payload


def track(handler):
    # These bytes are metadata only, not encoded pictures or audio packets.
    return box("trak",box("mdia",box("hdlr",bytes(8)+handler.encode()+bytes(12))))


def synthetic(handlers,fragmented=False):
    top=box("ftyp",b"isom"+bytes(8))
    # Uninterpreted sentinel padding stands where an mdat payload would be.
    # Header reader may never enter the sentinel span.
    payload=b"X"*120
    media=box("mdat",payload,extended=True)
    lo=len(top)+16;hi=lo+len(payload)
    movie=box("moov",b"".join(track(h) for h in handlers)+(box("mvex") if fragmented else b""))
    data=top+media+movie
    calls=[]
    def read_at(start,count):
        assert count in (8,12)
        assert not (start<hi and start+count>lo),"A header reader entered declared mdat payload"
        calls.append((start,count))
        return data[start:start+count]
    return read_at,len(data),calls


class HeaderOnlyInventoryTests(unittest.TestCase):
    def test_exact_video_only_and_audio_unknown_rejected(self):
        for handlers,video_only in ((["vide"],True),(["vide","soun"],False),(["soun"],False),
                                    (["vide","text"],False),(["vide","vide"],False)):
            with self.subTest(handlers=handlers):
                read,n,calls=synthetic(handlers)
                row=d.inspect_inventory(read,n)
                self.assertEqual(row["track_handlers"],handlers)
                self.assertEqual(row["audio_tracks"],handlers.count("soun"))
                self.assertIs(row["exact_video_only_inventory"],video_only)
                self.assertGreater(len(calls),0)

    def test_fragmented_and_malformed_extended_headers_fail_closed(self):
        read,n,_=synthetic(["vide"],fragmented=True)
        with self.assertRaises(d.HeaderInventoryError):d.inspect_inventory(read,n)
        malformed=int(1).to_bytes(4,"big")+b"mdat"  # missing extended size
        calls=[]
        def read_at(s,n):
            calls.append((s,n))
            return malformed[s:s+n]
        with self.assertRaises(d.HeaderInventoryError):d.box_children(read_at,0,len(malformed))
        self.assertEqual(calls,[(0,8)])  # no out-of-parent extended read

    def test_changed_ignored_or_redirected_ranges_never_read_body(self):
        r=d.PinnedHeader.__new__(d.PinnedHeader)
        r.path="/content/dam/science/cds/svs/test"
        r.length=100;r.etag='"v1"';r.requests=0;r.requested_header_bytes=0;r.deadline=time.monotonic()+120
        correct={"Content-Range":"bytes 8-15/100","Content-Length":"8","ETag":'"v1"'}
        variants=((200,correct),(302,correct),(206,dict(correct,ETag='"v2"')),
                  (206,dict(correct,**{"Content-Range":"bytes 8-16/100"})),
                  (206,dict(correct,**{"Content-Length":"100"})),
                  (206,dict(correct,**{"Content-Encoding":"gzip"})))
        for status,headers in variants:
            response=mock.Mock(status=status)
            response.getheader.side_effect=lambda k:headers.get(k)
            connection=mock.Mock()
            connection.getresponse.return_value=response
            with mock.patch.object(d.http.client,"HTTPSConnection",return_value=connection):
                with self.assertRaises(d.HeaderInventoryError):r.read_at(8,8)
            response.read.assert_not_called()
            connection.close.assert_called_once()
        response=mock.Mock(status=206)
        response.getheader.side_effect=lambda k:correct.get(k)
        response.read.return_value=b"\x00\x00\x00\x08free"
        connection=mock.Mock()
        connection.getresponse.return_value=response
        with mock.patch.object(d.http.client,"HTTPSConnection",return_value=connection):
            self.assertEqual(r.read_at(8,8),b"\x00\x00\x00\x08free")
        response.read.assert_called_once_with(8)
        self.assertEqual(connection.request.call_args.kwargs["headers"]["If-Match"],'"v1"')

    def test_header_gate_if_either_audio_does_not_attempt_full_fetch(self):
        rows=[mock.Mock(),mock.Mock()]
        rows[0].inventory.return_value={"exact_video_only_inventory":True,"track_handlers":["vide"]}
        rows[1].inventory.return_value={"exact_video_only_inventory":False,"track_handlers":["vide","soun"]}
        with mock.patch.object(d,"PinnedHeader",side_effect=rows):
            with self.assertRaises(d.HeaderInventoryError):d.header_preflight(None)
        for row in rows:row.obtain_verified_video_only.assert_not_called()

    def test_head_strong_validator_required_no_response_body(self):
        for etag in (None,'W/"weak"'):
            response=mock.Mock(status=200)
            response.getheader.side_effect=lambda k:{"Content-Length":"100","ETag":etag,"Accept-Ranges":"bytes"}.get(k)
            connection=mock.Mock();connection.getresponse.return_value=response
            with mock.patch.object(d.http.client,"HTTPSConnection",return_value=connection):
                with self.assertRaises(d.HeaderInventoryError):d.PinnedHeader(d.CASES[0]["url"])
            response.read.assert_not_called()
            connection.close.assert_called_once()
