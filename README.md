# PDF2ZH 学术论文翻译 Skill

把英文论文做成 **左页原文、右页中文** 的保版式 PDF。先用官方原版 PDFMathTranslate 1.x（`pdf2zh`）跑出底稿，再对照原文逐段逐句审校，直接在右页修掉错译、补上漏译。交付的是修订过的 PDF，不是机器译稿或审校报告。

## 怎么用

把整个仓库目录作为一个 Skill 加入支持 `SKILL.md` 的环境。在 Codex 中，也可以把仓库克隆到项目的 `.agents/skills/pdf2zh-paper-translation`。重新打开项目后，给出论文 PDF 或 DOI，并说：

> 用 $pdf2zh-paper-translation 做这篇论文的左右对照终版。逐段逐句核对，在译页的原位置修复错译和漏译。

- [SKILL.md](SKILL.md)：完整工作流程和交付标准。
- [操作参考](references/pdf-workflow.md)：原版命令、版权与后端选择、修补清单和验收方法。
- [配页与修补脚本](scripts/patch_spread.py)：需要 Python 和 PyMuPDF。它处理已审校的文本框，不负责翻译，也不能代替逐页验收。

## 设计边界

保留英文原页、图表、展示公式和正确译文，只动右侧需要修正的文字。对受限或未获授权的文献，不绕过访问限制、不擅自把私有稿件发给翻译服务。本仓库不附带论文或译文样本，也不包含 PDF2ZH 本体；上游见 [PDFMathTranslate](https://github.com/Byaidu/PDFMathTranslate)。

