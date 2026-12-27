"""V0.2.0 offline acceptance regressions."""
import unittest, runpy, json
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch, Mock
import app_paths, item_variables, item_identity, ocr_workspace, ui
from test_release_047 import analysis

class ReleaseAudit(unittest.TestCase):
    def test_actual_defense_wins_and_max_only_is_unconfirmed(self):
        lines=('谜团','[MAX:775DEF]','法师铠甲','防御:1042','+11%强化防御(EDef)','+752 防御(DEF)','镶孔 (3)')
        def extract(raw):
            return item_variables.extract_variables('runeword:body_armor:enigma','谜团','符文之语',raw,start_line=3,allow_pre_start_metadata=True)
        m=extract(lines).matches[0]
        self.assertEqual((m.value,m.line_index),(752,5))
        lines=lines[:5]+lines[-1:];ident=item_identity.identify_lines(lines);x=extract(lines)
        self.assertEqual(x.matches[0].value,775)
        _,editable,_=ocr_workspace._analysis_fields(ident,x,None,None)
        f=next(f for f in editable if f.key=='符文防御')
        self.assertEqual(f.recognized,'')
        self.assertIn('标题提示 775',f.label)

    def test_empty_form_editor_remains_available(self):
        a=analysis(('飞翔之靴','yellow'),('重靴','yellow'),('防御:11','neutral'),('+30% 更快跑速','blue'),('+20 力量','blue'))
        f=next(f for f in a.editable if f.key=='form')
        self.assertEqual(f.recognized,'')

    def test_previous_ocr_shape_payload_compatibility(self):
        app=ui.QApplication.instance() or ui.QApplication([])
        w=ui.MainWindow();self.addCleanup(w.close)
        identity=NS(candidates=[NS(category='暗金',name='狮鹫之眼',key='griffons-eye')])
        match=NS(definition=NS(label='闪电技能伤害'),status='matched',value=13)
        w.apply_ocr_result(dict(identity=identity,variables=NS(matches=[match])))
        self.assertEqual(w._collect_settings().ranges,{'闪电技能伤害':(13,13)})

    def test_launcher_error_visible_even_if_log_fails(self):
        main=runpy.run_path(str(Path(__file__).with_name('launcher.pyw')))['main'];msg=Mock()
        with patch('app.main',side_effect=ValueError('synthetic launch error')),patch('pathlib.Path.write_text',side_effect=OSError('read-only volume')),patch.dict(main.__globals__,{'show_error':msg}):
            self.assertEqual(main(),1)
            self.assertIn('synthetic launch error',msg.call_args.args[0])
            self.assertIn('无法保存',msg.call_args.args[0])

    def test_packaging_resources_and_versions(self):
        root=app_paths.PROJECT_ROOT
        self.assertEqual(app_paths.validation_error(),'')
        self.assertTrue(app_paths.APP_ICON.is_file())
        for p in [*root.joinpath('data').glob('*.json'),app_paths.DATABASE_PATH,app_paths.CATALOG_PATH]:
            json.loads(p.read_text(encoding='utf-8'))
        for n in ('run.bat','启动查价器.bat','启动查价器(调试).bat'):
            self.assertIn(r'set "PY=%~dp0..\.venv-d2rprice\Scripts\python',root.joinpath(n).read_text())
        for n in ('build.ps1','release.ps1','assets/version_info.txt','installer/D2RPriceDesktop.iss'):
            self.assertIn(app_paths.APP_VERSION,root.joinpath(n).read_text())
