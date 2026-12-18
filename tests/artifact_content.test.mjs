import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { placeholderErrors, placeholderIssue } from '../scripts/artifact_content.mjs';
import { scratch, write } from './helpers.mjs';

const payload = JSON.stringify({ copy: '公开联系方式尚未提供' }).replace('公', '\\u516c');
const cases = {
  'placeholder email': ['hello@bifang.invalid', 'contact@brand.test', 'sales@sub.brand.example', 'support&#64;bifang&#46;invalid'],
  'internal production note': ['本地<span>设计</span>预览', '<div aria-label="公开联系方式尚未提供"></div>',
    '<img alt="当前资料明确了上述能力">', '本站不把这些未知信息写成已验证承诺。', '<!-- 本地设计预览 -->',
    '<footer>Local preview / Not published</footer>', 'This article is a website preview draft.', '<script>' + payload + '</script>'],
  'draft publication badge': ['<span class="pill">草稿</span>', '<span class="badge"><b>Draft</b></span>', '<aside class="draft-note">内容草稿</aside>'],
  'placeholder URL': ['https://example.net/docs', 'http://localhost:1313/', 'https://yourdomain.com'],
  'placeholder phone': ['138 0013 8000', '555-123-4567', '400-000-0000'],
  'replacement instruction placeholder': ['TBD', '请替换', '待完善'],
  'English organization placeholder': ['Example Company', 'Your Brand'],
  'Chinese organization placeholder': ['某某科技', '测试公司'],
  'Lorem ipsum placeholder': ['Lorem Ipsum'],
  'template token placeholder': ['{{email}}', '[Company Name]'],
};
for (const [label, values] of Object.entries(cases)) for (const value of values) {
  test('检查产物 ' + value, t => assert.equal(placeholderIssue(write(scratch(t), 'index.html', value)), label));
}
test('前端脚本和 JSON 转义不能掩盖内部文字，报告使用产物相对路径', t => {
  const root = scratch(t);
  write(root, 'docs/site/content.md', '本地设计预览');
  write(root, 'public/assets/copy.json', payload);
  assert.deepEqual(placeholderErrors(path.join(root, 'public')), ['website artifact contains internal production note: assets/copy.json']);
  assert.equal(placeholderIssue(write(root, 'app.js', 'window.copy = ' + payload + ';')), 'internal production note');
  assert.equal(placeholderIssue(write(root, 'api.json', '{"email":"a\\u0040b.invalid"}')), 'placeholder email');
});
test('教程、实际业务状态、二进制内容和普通联系地址不误报', t => {
  const root = scratch(t);
  for (const value of ['如何保存草稿<pre><code>本地设计预览</code></pre>', '目前不收费，无需信用卡。', '没有符合当前筛选条件的文章。',
    '此版本不支持 Windows 7。', '联系 hello@examplelabs.com。', '\0本地设计预览', Buffer.from([255, 254])]) {
    assert.equal(placeholderIssue(write(root, 'page.html', value)), null);
  }
});
test('模拟联系方式仅允许登记地址的纯文本，本地地址的豁免精确到端口', t => {
  const root = scratch(t), origin = 'http://localhost:1313', email = 'a@b.invalid';
  const scan = content => placeholderIssue(write(root, 'index.html', content), origin, new Set([email]));
  assert.equal(scan(origin + '/page ' + email), null);
  assert.equal(scan('mailto:' + email), 'actionable demo contact');
  assert.equal(scan(email + ' unlisted@b.invalid'), 'placeholder email');
  assert.equal(scan(origin + '1/'), 'placeholder URL');
});
