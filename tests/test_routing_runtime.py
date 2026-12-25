"""Seed-independent regression for quantitative reference/advisory separation.

Fixture bytes are stand-ins for already measured visual records. No media or
model is accessed. These tests are valid after the bundled library expands.
"""
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import references


class RoutingRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.index=self.enterContext(references.Index(self.root/'reference_index.sqlite3'))
        self.curated('one','River restoration documentary','Restoration studio',
            ['river restoration','stream habitat'],'river restoration stream habitat',shot=1.2)
        self.curated('two','Ada Example performance','Independent filmmaker',
            ['Ada Example','artist performance'],'performer on stage',shot=.4)
        self.curated('three','Typography showcase','Design studio',
            ['typography','motion design'],'animated letterforms and logo',shot=.7)

    def curated(self,ident,title,credit,tags,content,shot):
        path=self.root/(ident+'.fixture');path.write_bytes(('numeric fixture '+ident).encode())
        source=dict(approved_visual_only=True,url='https://example.invalid/'+ident,
                    rights_url='https://example.invalid/license',credit=credit,title=title,license='CC0',
                    source_duration=12.,sample_windows=[[0.,12.]],tags=tags)
        profile=dict(dur=12.,shot=shot,pace_shots=6,pace_coverage=.8,observed_hold_max=3.,cut_density=.5,
                     bw=.2,lum=75,sat=65,palette='film',ai=dict(content=content,zoom=.8,flash=.9))
        self.assertTrue(self.index.register_curated_visual(path,source,profile))

    def test_explicit_context_and_entity_routing(self):
        positive=self.index.route_style('river restoration graphic music',topic='river restoration',
                  brief='River restoration stream habitat')
        self.assertEqual([x['title'] for x in positive['matched']],['River restoration documentary'])
        ambiguous=self.index.route_style('river restoration',topic='river restoration',
                  brief='Underwater nuclear reactor maintenance')
        self.assertFalse(ambiguous['matched']);self.assertTrue(ambiguous['advisory'])
        restricted=self.index.route_style('river restoration',topic='river restoration',
                  brief='River restoration without outdoor footage; only flooded city streets')
        self.assertEqual(restricted['kind'],'unverified scene restriction')
        self.assertFalse(restricted['matched']);self.assertTrue(restricted['advisory'])
        named=self.index.route_style('Ada Example',topic='Ada Example',brief='Portrait of Ada Example',subject='Ada Example')
        self.assertEqual(named['kind'],'unverified entity/identity')
        self.assertFalse(named['matched']);self.assertEqual(named['advisory'][0]['title'],'Ada Example performance')
        style=self.index.route_style('typography film',topic='typography',brief='Style-only inspiration, no flash')
        self.assertEqual(style['kind'],'explicit style-only');self.assertEqual(style['matched'][0]['title'],'Typography showcase')
        self.assertEqual(self.index.stats(),dict(indexed=3,measured=3))

    def test_live_reference_payload_and_prior_isolation(self):
        import editor_ai as editor
        user=dict(shot=2.3,palette='mono',hits=.4)
        with mock.patch.object(editor,'CACHE',self.root),mock.patch.object(editor,'DATA',self.root), \
             mock.patch.object(editor,'_search',return_value=[]), \
             mock.patch.object(editor,'measure_clip',side_effect=AssertionError('no media in routing unit test')), \
             mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(self.root/'empty')}):
            result=editor.find_inspiration('Ada Example',self.root,None,topic='Ada Example',
                    reference_brief='Portrait of Ada Example',requested_subject='Ada Example',deep=0,
                    song='Typography',extra_queries=['cinematic river restoration'])
        self.assertFalse(result.get('learned',False));self.assertEqual(result['watched'],0)
        self.assertEqual(result['measured_library'],3)
        a=result['reference_profiles'][0];audit=result['reference_advisory_audit'][0]
        self.assertEqual(a['relevance'],'unverified lexical topic suggestion')
        self.assertIn('no numeric style vote',a['admission'])
        self.assertEqual(a['techniques']['ai']['content'],'performer on stage')
        self.assertNotIn('zoom',a['techniques']['ai']);self.assertNotIn('shot',a['techniques'])
        self.assertEqual(audit['techniques']['shot'],.4)
        self.assertEqual(editor.reference_style(user,result),user)
        poison=dict(result,shot=.25,ai={'zoom':.99,'flash':.95},bw=.9,lum=15)
        for seed in range(5):
            self.assertEqual(editor.make_style('montage','normal',poison,user,random.Random(seed)),
                             editor.make_style('montage','normal',None,user,random.Random(seed)))
            self.assertEqual(editor.choose_edit_style({},poison,{},random.Random(seed)),
                             editor.choose_edit_style({},None,{},random.Random(seed)))
