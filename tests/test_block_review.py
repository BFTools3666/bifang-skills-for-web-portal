"""复现锚点齐全但内容空薄，以及实际证据未绑定的失败路径。"""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

import test_local_acceptance as fixture
from audit_site import audit
from block_dom import Document, heading_text
from site_quality import catalog, blueprint

SOURCE=Path(__file__).resolve().parents[1]


class ActualBlockReviewTests(unittest.TestCase):
    def setUp(self):
        self.local=fixture.LocalAcceptanceTests()
        self.local.setUp()
        self.addCleanup(self.local.doCleanups)
        self.root=self.local.root
        self.path=self.local.make_report()
        self.review_path=self.path.parent/'block-review.json'

    def change_review(self, mutate):
        value=json.loads(self.review_path.read_bytes());mutate(value)
        self.review_path.write_text(json.dumps(value),encoding='utf-8')
        def update(report):
            for check in report['checks']:
                for evidence in check['evidence']:
                    if evidence['path']=='block-review.json':
                        evidence['sha256']=hashlib.sha256(self.review_path.read_bytes()).hexdigest()
        self.local.edit(self.path,update,refresh=True)

    def fail(self, fragment):
        self.local.assert_failed(self.path,fragment)

    def test_current_contract_covers_all_types_and_columns(self):
        data=catalog(SOURCE)
        count=0
        for site_type in data['types']:
            for family in data['families']:
                for block in blueprint(data,site_type,family)['blocks']:
                    self.assertTrue(block['minimum'])
                    self.assertTrue(block['layoutRule'])
                    self.assertNotIn('$',block['layoutRule'])
                    for criterion in block['minimum']:
                        self.assertNotIn('$',criterion['requirement'])
                    count+=1
        self.assertGreater(count,400)
        enterprise=blueprint(data,'corporate','downloads')
        platforms=next(b for b in enterprise['blocks'] if b['id']=='platforms')
        self.assertIn('手册',platforms['minimum'][0]['requirement'])

    def test_html_and_complete_bound_review_pass(self):
        result=audit(self.root,'local',self.path)
        self.assertEqual(result['status'],'passed',result)
        self.assertFalse(result['releaseEligible'])

    def test_all_anchors_with_only_headings_links_and_hidden_body_fail(self):
        html=self.root/'dist/index.html'
        text=html.read_text(encoding='utf-8')
        text=text.replace('<p>Actual task explanation and result.</p>','<p hidden>Actual task explanation and result.</p>')
        text=text.replace('<figure>','<figure hidden>')
        html.write_text(text,encoding='utf-8')
        self.local.edit(self.path,lambda r:None,refresh=True)
        self.fail('heading/link-only')

    def test_heading_child_cannot_be_counted_as_body(self):
        document=Document('<section id="block"><h2><span id="fake">Looks like body</span></h2><a href="/">Read</a></section>')
        self.assertEqual(document.anchor('fake').text(body=True),'')

    def test_short_title_criterion_uses_visible_heading_only(self):
        # 博客短标题可独立通过标题项，不能借此把其他区块的标题算作正文。
        doc = Document('<section id="intro"><h1>博客<span hidden>隐藏</span></h1></section>')
        self.assertEqual(heading_text(doc.anchor('intro')), '博客')
        self.assertEqual(doc.anchor('intro').text(body=True), '')
        for markup in ('<p>博客</p>', '<h1 hidden>博客</h1>', '<h1 aria-label="博客"></h1>',
                       '<h1><span style="display:none">博客</span></h1>'):
            doc = Document('<section id="intro">'+markup+'</section>')
            self.assertEqual(heading_text(doc.anchor('intro')), '')

    def test_fake_quote_does_not_pass_by_nonempty_observation(self):
        self.change_review(lambda r:r['entries'][0]['criteria']['content']['targets'][0].update(quote='Invented review text'))
        self.fail('excerpt must occur')

    def test_body_from_other_block_cannot_be_borrowed(self):
        report=json.loads(self.path.read_bytes())
        self.change_review(lambda r:r['entries'][0]['criteria']['content']['targets'][0].update(anchor=report['blockCoverage'][1]['anchor']))
        self.fail('inside its visible block')

    def test_missing_media_cannot_pass_with_retained_caption(self):
        html=self.root/'dist/index.html'
        html.write_text(html.read_text(encoding='utf-8').replace('<figure>','<div>').replace('</figure>','</div>'),encoding='utf-8')
        self.local.edit(self.path,lambda r:None,refresh=True)
        self.fail('informative media required')

    def test_missing_control_cannot_pass_with_plain_link_text(self):
        html=self.root/'dist/index.html'
        html.write_text(html.read_text(encoding='utf-8').replace('<a href="/support/">Read details</a>','<span>Read details</span>'),encoding='utf-8')
        self.local.edit(self.path,lambda r:None,refresh=True)
        self.fail('actual control required')

    def test_missing_minimum_or_block_review_is_rejected(self):
        self.change_review(lambda r:r['entries'][0]['criteria'].pop('content'))
        self.fail('minimum content criteria')

    def test_marketing_benefit_basis_cannot_be_omitted_from_actual_review(self):
        # 新的收益依据必须进入实际复核；只有内容区的已通过记录还不够。
        def remove_basis(review):
            entry=next(e for e in review['entries'] if e['familyId']=='home' and e['blockId']=='value')
            entry['criteria'].pop('basis')
        self.change_review(remove_basis)
        self.fail('minimum content criteria')

    def test_missing_language_or_block_review_is_rejected(self):
        self.change_review(lambda r:r['entries'].pop())
        self.fail('all blocks and languages')

    def test_missing_mobile_evidence_cannot_pass(self):
        self.change_review(lambda r:r['entries'][0]['layout']['mobile'].update(evidence='unknown.png'))
        self.fail('bound visual-design')

    def test_unfinished_review_remains_unfinished(self):
        self.change_review(lambda r:r['entries'][0].update(status='not-run'))
        self.fail('not passed')

    def test_old_report_cannot_bypass_review(self):
        self.local.edit(self.path,lambda r:r.update(schemaVersion=2))
        self.fail('local report')

    def test_action_block_may_remain_heading_and_real_control(self):
        report=json.loads(self.path.read_bytes())
        location=next(e for e in report['blockCoverage'] if e['familyId']=='home' and e['blockId']=='action')
        html=self.root/'dist/index.html'
        import re
        text=html.read_text(encoding='utf-8')
        pattern='<section id="'+re.escape(location['anchor'])+'">.*?</section>'
        text=re.sub(pattern, '<section id="'+location['anchor']+'"><h2>Start now</h2><a href="/support/">Read details</a></section>', text)
        html.write_text(text,encoding='utf-8')
        self.local.edit(self.path,lambda r:None,refresh=True)
        result=audit(self.root,'local',self.path)
        self.assertEqual(result['status'],'passed',result)

    def test_route_statistics_alone_do_not_satisfy_page_coverage(self):
        def remove(report):
            check=next(c for c in report['checks'] if c['id']=='page-coverage')
            check['evidence']=[e for e in check['evidence'] if e['path']!='block-review.json']
        self.local.edit(self.path,remove)
        self.fail('requires bound block-review.json')

    def test_scaffold_outputs_not_run_without_overwriting_evidence(self):
        before=self.review_path.read_bytes()
        command=[sys.executable,'-X','utf8','-B',str(self.root/'scripts/block_review.py'),'--root',str(self.root),'--scaffold',str(self.path)]
        result=subprocess.run(command,capture_output=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        scaffold=json.loads(result.stdout)
        self.assertTrue(all(e['status']=='not-run' for e in scaffold['entries']))
        self.assertTrue(scaffold['entries'][0]['criteria']['content']['targets'])
        self.assertEqual(scaffold['entries'][0]['criteria']['content']['observation'],'')
        self.assertEqual(self.review_path.read_bytes(),before)

    def test_draft_binds_real_bytes_and_rejects_empty_scaffold(self):
        """初次使用不要求手算摘要，也不能把空模板当作有效的页面覆盖。"""
        command = [sys.executable, "-X", "utf8", "-B", str(self.root / "scripts/block_review.py")]
        blank = subprocess.run([*command, "--scaffold", str(self.root / "templates/local-acceptance.json")],
                               capture_output=True, encoding="utf-8")
        self.assertNotEqual(blank.returncode, 0)
        self.assertIn("--draft", blank.stderr)
        self.assertNotIn("Traceback", blank.stderr)
        invalid = subprocess.run([*command, "--draft", "../x", "--preview-origin", "http://127.0.0.1:1313"],
                                 capture_output=True, encoding="utf-8")
        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("invalid report ID", invalid.stderr)
        original = self.path.read_bytes()
        report = json.loads(original)
        result = subprocess.run([*command, "--draft", "next", "--preview-origin", "http://127.0.0.1:1313"],
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        draft = json.loads(result.stdout)
        for key in ("source", "inputs", "artifact"):
            self.assertEqual(draft[key], report[key])
        self.assertEqual(draft["status"], "not-run")
        self.assertTrue(all(not entry["reason"] for entry in draft["deferred"]))
        self.assertEqual(len(draft["blockCoverage"]), len(report["blockCoverage"]))
        self.assertEqual({c["id"] for c in draft["checks"]}, {c["id"] for c in report["checks"]})
        self.assertTrue(all(c["status"] == "not-run" and not c["evidence"] for c in draft["checks"]))
        self.assertEqual(self.path.read_bytes(), original)


if __name__=='__main__':unittest.main()
