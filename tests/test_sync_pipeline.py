# -*- coding: utf-8 -*-
"""VitePress 同步引擎解析与原子落盘测试。"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import sync_official_docs as sync  # noqa: E402


SAMPLE_VP_HTML = """
<html><body><main class="main"><div class="vp-doc _test">
<h2 id="canseenew">CanSeeNew <a class="header-anchor" href="#canseenew">&#8203;</a></h2>
<p><span>服务端</span><span>客户端</span></p>
<h3 id="服务端接口">服务端接口</h3>
<p>method in mod.server.component.gameCompServer.GameComponentServer</p>
<ul>
  <li><p>描述</p><p>判断起始对象是否可看见目标对象</p></li>
  <li><p>参数</p>
    <table><thead><tr><th>参数名</th><th>数据类型</th><th>说明</th></tr></thead>
    <tbody>
      <tr><td>fromId</td><td>str</td><td>起始对象</td></tr>
      <tr><td>targetId</td><td>str</td><td>目标对象</td></tr>
    </tbody></table>
  </li>
  <li><p>返回值</p>
    <table><thead><tr><th>数据类型</th><th>说明</th></tr></thead>
    <tbody><tr><td>bool</td><td>是否可见</td></tr></tbody></table>
  </li>
  <li><p>备注</p>
    <ul>
      <li>第一条备注
        <pre><code><span class="line">x = 1</span>
<span class="line">y = 2</span></code></pre>
      </li>
    </ul>
  </li>
  <li><p>示例</p>
    <div class="language-python"><button title="Copy Code" class="copy"></button><span class="lang">python</span>
    <pre><code><span class="line">comp.CanSeeNew(a, b)</span></code></pre></div>
  </li>
</ul>
<h3 id="客户端接口">客户端接口</h3>
<p>method in mod.client.component.gameCompClient.GameComponentClient</p>
<ul>
  <li><p>描述</p><p>客户端判断可见</p></li>
  <li><p>参数</p>
    <table><thead><tr><th>参数名</th><th>数据类型</th><th>说明</th></tr></thead>
    <tbody><tr><td>fromId</td><td>str</td><td>起始</td></tr></tbody></table>
  </li>
</ul>
</div></main></body></html>
"""


class SyncPipelineTest(unittest.TestCase):
    def test_vp_doc_extraction_and_dual_side_split(self):
        vp = sync.extract_vp_doc_html(SAMPLE_VP_HTML)
        sec = sync.extract_heading_section(vp, "CanSeeNew", "服务端接口")
        sides = sync.split_side_sections(sec)
        self.assertIn("服务端", sides)
        self.assertIn("客户端", sides)
        s_params = sync.parse_params(sides["服务端"])
        c_params = sync.parse_params(sides["客户端"])
        self.assertEqual(["fromId", "targetId"], [p["param_name"] for p in s_params])
        self.assertEqual(["fromId"], [p["param_name"] for p in c_params])
        remarks = sync.parse_remarks(sides["服务端"])
        self.assertEqual(1, len(remarks))
        self.assertIn("x = 1\ny = 2", remarks[0])
        examples = sync.parse_examples(sides["服务端"])
        self.assertEqual(["comp.CanSeeNew(a, b)"], examples)

    def test_markdown_converter_strips_noise(self):
        vp = sync.extract_vp_doc_html(SAMPLE_VP_HTML)
        md = sync.html_to_markdown(vp, "https://mc.163.com/newdev/docs/api/ModAPI-Beta/jiekou/shijie/ditu.html")
        self.assertNotIn("Copy Code", md)
        self.assertNotIn("\u200b", md)
        self.assertIn("## CanSeeNew", md)

    def test_atomic_write_and_whitelist_annotation(self):
        wl_html = '<main><div class="vp-doc"><table><tr><td>json</td><td>ast（3.3新增）</td></tr></table></div></main>'
        entries = sync.parse_python_whitelist_entries(wl_html)
        self.assertEqual(["json", "ast"], [e["normalized_name"] for e in entries])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "a.txt"
            target.write_text("orig", encoding="utf-8")
            sync.write_files_atomically(root, {target: "new"})
            self.assertEqual("new", target.read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):
                sync.write_files_atomically(root, {root.parent / "escape.txt": "bad"})


if __name__ == "__main__":
    unittest.main()
