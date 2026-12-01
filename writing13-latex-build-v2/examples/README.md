# 示例说明（写作13｜LaTeX 写作与编译）

本目录与 `selftest/` 中的材料均为**合成示例，不是任何正式案例的结果**，仅用于演示输入格式与断言。

合成长文档：含 1 个大小写不一致的标签引用、1 个缺 `\end{document}`，验证修复与 diff 生成。

复现：

```bash
python -B selftest/run_selftest.py
```
