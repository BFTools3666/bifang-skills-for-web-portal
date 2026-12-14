"""为机器门禁生成隔离HTML与自报证据；这些内容不是网站设计验收结果。"""
import hashlib
import json
from site_quality import catalog, blueprint, marker
from block_review import scaffold


def add_block_fixture(root, report, *, use_coverage=False):
    """共享夹具只验证覆盖/绑定；实际语义和画面测试须在浏览器执行。"""
    plan = marker((root / "docs/site/structure.md").read_text(encoding="utf-8"), "harness-page-blocks:v1")
    profile = json.loads((root / ".harness/site-profile.json").read_bytes())
    coverage = report.get("blockCoverage", []) if use_coverage else []
    if not coverage:
        coverage = [{"familyId": family, "blockId": block["id"], "language": language,
                     "path": "index.html", "anchor": f"{family}-{block['id']}-{language}"}
                    for family, spec in plan["families"].items() for block in spec["blocks"]
                    for language in profile["languages"]]
    html = '<!doctype html><html lang="en"><head><title>Machine fixture</title></head><body><main id="home">Fixture main</main><section id="features">Fixture capabilities</section>'
    for entry in coverage:
        html += (f'<section id="{entry["anchor"]}"><h2>Fixture heading</h2>'
                 '<p>Actual task explanation and result.</p>'
                 '<figure><figcaption>Interface fixture description</figcaption><div>Source and result</div></figure>'
                 '<a href="/support/">Read details</a></section>')
    html += '</body></html>'
    (root / 'dist/index.html').write_text(html, encoding='utf-8')
    review = scaffold(root, plan, coverage)
    review.update(reviewer='isolated unit fixture', method='user-manual', recordedAt='2026-10-21T00:00:00Z')
    data = catalog(root)
    for entry, location in zip(review['entries'], coverage):
        spec = next(b for b in blueprint(data,plan['siteType'],entry['familyId'])['blocks'] if b['id']==entry['blockId'])
        for criterion in spec['minimum']:
            quote = {'heading':'Fixture heading', 'body':'Actual task explanation and result.', 'media':'Interface fixture description', 'control':'Read details'}[criterion['kind']]
            entry['criteria'][criterion['id']] = {'targets':[{'anchor':location['anchor'],'quote':quote}],
                                                  'observation':'Unit fixture exercises binding only; not a real quality conclusion.'}
        entry['status']='passed'
        entry['planDeviation']='Fixture matches test plan only.'
        for view, size in [('desktop','1440x900'),('mobile','390x844')]:
            entry['layout'][view]={'evidence':'local-visual-design.txt','viewport':size,'observation':'Isolated fixture; no browser evidence claimed.'}
    destination=root/'release/local-1/block-review.json'
    destination.write_text(json.dumps(review,ensure_ascii=False),encoding='utf-8')
    for check in report['checks']:
        if check['id']=='page-coverage':
            check['evidence']=[e for e in check['evidence'] if e['path']!='block-review.json']
            check['evidence'].append({'path':'block-review.json','sha256':hashlib.sha256(destination.read_bytes()).hexdigest()})
    report.update(schemaVersion=3,contentMode=report.get('contentMode','formal'),blockCoverage=coverage)
