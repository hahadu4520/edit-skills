#!/usr/bin/env python3
"""edit-skills 跨平台一键同步分发器（shared/sync.py）。

替代原先仅支持 bash 的 sync.sh，在 Windows / macOS / Linux 下表现 100% 一致：
1. 将 shared/plan/ 统一双层分镜引擎同步至所有剪辑插件（含上游 style-deconstruct 与全部下游插件）；
2. 将 shared/review/ 审片台同步至各下游插件；
3. 按每个插件自身 style.json 中声明的 templates 清单，按需将 shared/templates/ 的结构模板与 engine.py 打包进插件；
4. 将 shared/broll/ 与 shared/music/ 分发至需要的插件；
5. 若传入 --install-local，同步刷新本机 ~/.codex/skills、~/.claude/skills、~/.agents/skills 中的已安装技能目录。
"""
import json
import os
import shutil
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, ".."))
PLUGINS_DIR = os.path.join(REPO, "plugins")


def copy_files(src_dir, dst_dir, exts=None):
    os.makedirs(dst_dir, exist_ok=True)
    for fn in os.listdir(src_dir):
        sp = os.path.join(src_dir, fn)
        if os.path.isfile(sp) and (exts is None or fn.endswith(exts)):
            shutil.copy2(sp, os.path.join(dst_dir, fn))


def sync_repo():
    plugins = sorted([d for d in os.listdir(PLUGINS_DIR) if os.path.isdir(os.path.join(PLUGINS_DIR, d))])

    for p in plugins:
        skill_dir = os.path.join(PLUGINS_DIR, p, "skills", p)
        if not os.path.isdir(skill_dir):
            continue
        scripts_dir = os.path.join(skill_dir, "scripts")
        os.makedirs(scripts_dir, exist_ok=True)

        # 1. 所有插件均配备统一的 shared/plan/ 分镜策划与门禁引擎
        plan_dst = os.path.join(scripts_dir, "plan")
        copy_files(os.path.join(HERE, "plan"), plan_dst, (".py", ".json"))
        print(f"[sync] plan     -> {p}")

        # 2. 下游剪辑插件同步审片台 review/
        if p != "style-deconstruct":
            rev_dst = os.path.join(scripts_dir, "review")
            copy_files(os.path.join(HERE, "review"), rev_dst, (".py", ".html"))

        # 3. 若插件带有 style.json 且声明了 templates，则按需打包 engine.py + 勾选的模板
        style_path = os.path.join(skill_dir, "style.json")
        if os.path.isfile(style_path):
            st = json.load(open(style_path, encoding="utf-8"))
            tmpls = st.get("templates", {})
            has_tmpls = bool(tmpls.get("shots") or tmpls.get("sequences"))
            if has_tmpls:
                t_dst = os.path.join(scripts_dir, "templates")
                lib_dst = os.path.join(t_dst, "library")
                if os.path.exists(lib_dst):
                    shutil.rmtree(lib_dst)
                os.makedirs(os.path.join(lib_dst, "templates", "shots"), exist_ok=True)
                os.makedirs(os.path.join(lib_dst, "templates", "sequences"), exist_ok=True)
                shutil.copy2(os.path.join(HERE, "templates", "engine.py"), os.path.join(t_dst, "engine.py"))
                for kind in ("shots", "sequences"):
                    for tid, status in tmpls.get(kind, {}).items():
                        if status == "✗":
                            continue
                        for ext in (".json", ".jpg"):
                            cand = os.path.join(HERE, "templates", kind, tid + ext)
                            if os.path.isfile(cand):
                                shutil.copy2(cand, os.path.join(lib_dst, "templates", kind, tid + ext))
                print(f"[sync] template -> {p} (style={st.get('id')})")

            # 3b. 若 style.json 声明了 templates.blocks，则按需打包 shared/motion/ 与勾选的 L2 动效积木
            blocks = tmpls.get("blocks", {})
            if blocks:
                m_dst = os.path.join(scripts_dir, "motion")
                mlib_dst = os.path.join(m_dst, "library")
                if os.path.exists(mlib_dst):
                    shutil.rmtree(mlib_dst)
                os.makedirs(os.path.join(mlib_dst, "templates", "blocks"), exist_ok=True)
                os.makedirs(os.path.join(mlib_dst, "styles"), exist_ok=True)
                copy_files(os.path.join(HERE, "motion"), m_dst, (".js", ".mjs", ".py", ".md"))
                shutil.copy2(style_path, os.path.join(mlib_dst, "styles", f"{st.get('id', p)}.json"))
                for bid, status in blocks.items():
                    if status == "✗":
                        continue
                    src_b = os.path.join(REPO, "templates", "blocks", bid)
                    if os.path.isdir(src_b):
                        shutil.copytree(src_b, os.path.join(mlib_dst, "templates", "blocks", bid), dirs_exist_ok=True)
                print(f"[sync] motion   -> {p} (style={st.get('id')}, blocks={len(blocks)})")

        # 4. 动态视频帧预解、配乐工具与 3D 人像特效引擎按需同步
        if p in ("financial-explainer-edit", "vlog-beat-edit"):
            copy_files(os.path.join(HERE, "broll"), os.path.join(scripts_dir, "broll"), (".py",))
        if p == "vlog-beat-edit":
            copy_files(os.path.join(HERE, "music"), os.path.join(scripts_dir, "templates"), (".py",))
            copy_files(os.path.join(HERE, "vlog"), os.path.join(scripts_dir, "templates"), (".py",))
        if p in ("festive-3d-vfx", "motion-koubo-edit") and os.path.isdir(os.path.join(HERE, "vfx3d")):
            vfx_dst = os.path.join(scripts_dir, "vfx3d")
            if os.path.exists(vfx_dst):
                shutil.rmtree(vfx_dst)
            shutil.copytree(
                os.path.join(HERE, "vfx3d"), vfx_dst,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
            )
            print(f"[sync] vfx3d    -> {p}")

        # 5. 确保 AGENTS.md 存在且指向 SKILL.md，保障 Codex / 豆包工作 / Cursor 全兼容
        agents_md = os.path.join(skill_dir, "AGENTS.md")
        if not os.path.isfile(agents_md):
            with open(agents_md, "w", encoding="utf-8") as f:
                f.write(f"# {p}\n\n请完整阅读并严格遵循同目录下的 [SKILL.md](SKILL.md) 执行所有步骤与代码校验门禁。\n")


def sync_local_installs():
    home = os.path.expanduser("~")
    roots = [
        os.path.join(home, ".codex", "skills"),
        os.path.join(home, ".claude", "skills"),
        os.path.join(home, ".agents", "skills"),
    ]
    plugins = sorted([d for d in os.listdir(PLUGINS_DIR) if os.path.isdir(os.path.join(PLUGINS_DIR, d))])
    for r in roots:
        if not os.path.isdir(r):
            continue
        for p in plugins:
            src_skill = os.path.join(PLUGINS_DIR, p, "skills", p)
            dst_skill = os.path.join(r, p)
            if not os.path.isdir(src_skill):
                continue
            # 若已是软链/Junction 指向仓库则无需覆盖；若是普通目录或尚未安装的重点插件则同步非 venv 文件
            if os.path.isdir(dst_skill) and os.path.realpath(dst_skill) == os.path.realpath(src_skill):
                continue
            if os.path.isdir(dst_skill) or p in ("style-deconstruct", "financial-explainer-edit"):
                os.makedirs(dst_skill, exist_ok=True)
                for item in os.listdir(src_skill):
                    if item in ("venv", "__pycache__", ".git", "models"):
                        continue
                    s_it = os.path.join(src_skill, item)
                    d_it = os.path.join(dst_skill, item)
                    if os.path.isdir(s_it):
                        if os.path.exists(d_it):
                            shutil.rmtree(d_it)
                        shutil.copytree(s_it, d_it)
                    else:
                        shutil.copy2(s_it, d_it)
                print(f"[local-install] 已更新 {dst_skill}")


if __name__ == "__main__":
    sync_repo()
    if "--install-local" in sys.argv:
        sync_local_installs()
    print("✅ 全部插件同步完成！")
