"""Mocked native process only: no RIFE binary/model or audio is executed/fetched."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
import editor_ai as e


class RifeValidation(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.exe=self.root/'rife-ncnn-vulkan.exe';self.exe.write_bytes(b'mock executable')
        self.model=self.root/'rife-v4.6';self.model.mkdir()
        for name in ('flownet.bin','flownet.param'):(self.model/name).write_bytes(b'mock weights')
        self.state=dict(exe=None,model=None,checked=False,ok=False,assets=None,selection=None,device='')
        self.enterContext(mock.patch.dict(os.environ,{k:v for k,v in os.environ.items() if not k.startswith('EDITOR_RIFE')},clear=True))
        self.enterContext(mock.patch.multiple(e,CACHE=self.root,_RIFE=self.state))
        self.run=self.enterContext(mock.patch.object(e.subprocess,'run',side_effect=self.fake_run))

    def select(self):os.environ['EDITOR_RIFE']=str(self.exe)

    def fake_run(self,cmd,**kw):
        inputs=sorted(Path(cmd[cmd.index('-i')+1]).iterdir())
        images=[cv2.imread(str(i)) for i in inputs]
        n=int(cmd[cmd.index('-n')+1]);self.assertEqual(n%len(images),0)
        factor=n//len(images);out=Path(cmd[cmd.index('-o')+1]);a,mid,b=e._rife_test_triplet()
        for j in range(n):
            at,frac=divmod(j,factor)
            if at==len(images)-1 or frac==0:image=images[at]
            elif len(images)==2 and factor==2 and np.array_equal(images[0],a) and np.array_equal(images[1],b):image=mid
            else:image=cv2.addWeighted(images[at],1-frac/factor,images[at+1],frac/factor,0)
            self.assertTrue(cv2.imwrite(str(out/f'{j+1:08d}.png'),image))
        return mock.Mock(returncode=0)

    def fault(self,name):
        def damaged(cmd,**kw):
            ret=self.fake_run(cmd,**kw);out=Path(cmd[cmd.index('-o')+1]);files=sorted(out.iterdir())
            if name=='nonzero':ret.returncode=1
            elif name=='missing':files[1].unlink()
            elif name=='gap':files[1].rename(out/'00000099.png')
            elif name=='extra':(out/'extra.txt').write_text('unexpected')
            elif name=='wrong_size':cv2.imwrite(str(files[1]),np.zeros((16,16,3),np.uint8))
            elif name=='corrupt':files[1].write_bytes(b'Not a PNG')
            elif name=='tail':cv2.imwrite(str(files[-1]),cv2.imread(str(files[0])))
            elif name=='native':cv2.imwrite(str(files[-2]),cv2.imread(str(files[0])))
            elif name=='ghost':
                a,_,b=e._rife_test_triplet();cv2.imwrite(str(files[1]),cv2.addWeighted(a,.5,b,.5,0))
            elif name=='junk':cv2.imwrite(str(files[1]),np.full((128,128,3),122,np.uint8))
            return ret
        return damaged

    def test_default_off_no_arbitrary_cache_binary(self):
        root=self.root/'rife';root.mkdir();(root/'rife-ncnn-vulkan.exe').write_bytes(b'never execute')
        self.assertFalse(e.rife_setup());os.environ['EDITOR_RIFE']='off';self.assertFalse(e.rife_setup())
        os.environ['EDITOR_RIFE']=str(self.root/'missing.exe');self.assertFalse(e.rife_setup());self.run.assert_not_called()

    def test_wrong_digest_prevents_execution(self):
        self.select();os.environ['EDITOR_RIFE_SHA256']='0'*64
        self.assertFalse(e.rife_setup());self.run.assert_not_called()

    def test_digest_selection_tamper_even_same_stamp(self):
        self.select();os.environ['EDITOR_RIFE_DEVICE']='-1'
        for key,p in (('EDITOR_RIFE_SHA256',self.exe),('EDITOR_RIFE_MODEL_BIN_SHA256',self.model/'flownet.bin'),('EDITOR_RIFE_MODEL_PARAM_SHA256',self.model/'flownet.param')):
            os.environ[key]=hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertTrue(e.rife_setup());self.assertTrue(os.path.samefile(self.state['exe'],self.exe))
        self.assertTrue(os.path.samefile(self.state['model'],self.model))
        cmd=self.run.call_args.args[0];self.assertEqual(cmd[cmd.index('-n')+1],'4')
        self.assertEqual(cmd[cmd.index('-g')+1],'-1');self.assertEqual(cmd[cmd.index('-f')+1],'%08d.png')
        self.assertTrue(e.rife_setup());self.assertEqual(self.run.call_count,1)
        p=self.model/'flownet.bin';st=p.stat();p.write_bytes(b'x'*st.st_size);os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns))
        self.assertFalse(e.rife_setup());self.assertEqual(self.run.call_count,1)

    def test_missing_model_and_invalid_device(self):
        self.select();os.environ['EDITOR_RIFE_DEVICE']='invalid';self.assertFalse(e.rife_setup())
        os.environ.pop('EDITOR_RIFE_DEVICE');self.state.update(checked=False,ok=False)
        (self.model/'flownet.param').unlink();self.assertFalse(e.rife_setup());self.run.assert_not_called()

    def test_bad_output_ghosts_and_nonzero_rejected(self):
        self.select()
        for name in ('nonzero','missing','extra','gap','wrong_size','corrupt','tail','native','ghost','junk'):
            with self.subTest(fault=name):
                self.state.update(checked=False,ok=False,selection=None,assets=None)
                self.run.side_effect=self.fault(name);self.assertFalse(e.rife_setup())
                self.assertFalse(any(self.root.glob('rife-*/*/00000001.png')))

    def test_native_anchors_and_exact_fixed_fps(self):
        self.select();self.assertTrue(e.rife_setup());source=e._rife_test_triplet()
        with mock.patch.object(e,'ffmpeg_frames',side_effect=lambda *a,**k:(f for f in source)):
            seq,fps=e.rife_dense('mock',0,.1,128,128,30,3,self.root)
            self.assertEqual((len(seq),fps),(7,90.))
            for k,frame in enumerate(source):np.testing.assert_array_equal(seq[k*3],frame)
            cmd=self.run.call_args.args[0];self.assertEqual(cmd[cmd.index('-n')+1],'9')
            self.run.side_effect=self.fault('missing');self.assertIsNone(e.rife_dense('mock',0,.1,128,128,30,3,self.root))

    def test_cut_and_unknown_not_morphed_or_retimed(self):
        self.select();self.assertTrue(e.rife_setup());a,_,b=e._rife_test_triplet();cut=np.full(a.shape,225,np.uint8)
        self.assertFalse(e._same_temporal_scene(a,cut));self.assertFalse(e._same_temporal_scene(a,None));self.assertTrue(e._same_temporal_scene(a,b))
        before=self.run.call_count
        with mock.patch.object(e,'ffmpeg_frames',side_effect=lambda *a_,**k:(f for f in (a,cut))):
            self.assertIsNone(e.rife_dense('mock',0,.05,128,128,30,2,self.root))
            reader=e.ShotReader('mock',128,128,0.,.05,30);reader.hq=True
            np.testing.assert_array_equal(reader.get(.25/30,True),a);self.assertEqual(reader.sample_time,0.)
            np.testing.assert_array_equal(reader.get(.75/30,True),cut);self.assertAlmostEqual(reader.sample_time,1/30);reader.gen.close()
        self.assertEqual(before,self.run.call_count)
        for fn in (e.flow_interp,e.flow_interp2):
            np.testing.assert_array_equal(fn(a,cut,.25,{}),a);np.testing.assert_array_equal(fn(a,cut,.75,{}),cut)

    def test_short_memory_and_frame_bound_fail_closed(self):
        self.select();self.assertTrue(e.rife_setup());a,_,b=e._rife_test_triplet();before=self.run.call_count
        with mock.patch.object(e,'ffmpeg_frames',side_effect=lambda *a_,**k:(f for f in (a,b))):
            self.assertIsNone(e.rife_dense('mock',0,1.0,128,128,30,2,self.root))
            with mock.patch.object(e,'_RIFE_IMAGE_BUDGET',a.nbytes):self.assertIsNone(e.rife_dense('mock',0,.05,128,128,30,2,self.root))
            with mock.patch.object(e,'_RIFE_OUTPUT_LIMIT',3):self.assertIsNone(e.rife_dense('mock',0,.05,128,128,30,2,self.root))
        self.assertEqual(before,self.run.call_count)


if __name__=='__main__':unittest.main()
