"""CLI 入口：web / demo / seed / doctor / summary / export。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import typer
import uvicorn

from release_notes.adapters.db import DB_PATH, database_summary, init_db, store
from release_notes.app.release_service import sample_bundle
from release_notes.domain.release import export_pack, release_stats
from release_notes.iface.config import PRODUCT

app = typer.Typer(help="Release Notes：把代码改动整理成可追溯的发版说明。", no_args_is_help=True)


@app.command()
def web(host: str = "127.0.0.1", port: int = 8000, seed: bool = True) -> None:
    """启动 Web 工作台；默认在空库时写入样例。"""
    init_db()
    if seed:
        store.seed_if_empty()
    uvicorn.run("release_notes.iface.web:app", host=host, port=port, reload=False)


@app.command()
def demo(json_out: bool = False) -> None:
    """用内置样例跑一次，不写数据库。"""
    release = sample_bundle(PRODUCT["sample"])
    if json_out:
        typer.echo(json.dumps(release, ensure_ascii=False, indent=2))
        return
    stats = release["stats"]
    typer.echo(f"{release['version']} · {release['title']}")
    typer.echo(f"{stats['source_count']} 条来源 → {stats['total']} 条改动；兼容 {stats['compat']} 条；待补 {stats['needs_review']} 条。")
    for change in release["changes"]:
        typer.echo(f"{change['change_key']} [{change['category']}] {change['title']}")


@app.command()
def seed(reset: bool = typer.Option(True, "--reset/--no-reset", help="是否先清空业务表"), if_empty: bool = False) -> None:
    """写入样例发版稿。--if-empty 只在没有发版稿时写入。"""
    init_db()
    count = store.seed_if_empty() if if_empty else store.seed(reset=reset)
    typer.echo(f"seeded={count} db={DB_PATH}")


@app.command()
def doctor() -> None:
    """检查数据库、当前发版稿和阻塞项。"""
    init_db()
    data = database_summary()
    release = data["release"]
    if not release:
        typer.echo(f"version={PRODUCT['version']} status=empty db={DB_PATH}")
        raise typer.Exit(code=1)
    stats = release["stats"]
    typer.echo(
        f"version={PRODUCT['version']} status=ok db={DB_PATH} release={release['version']} "
        f"changes={stats['total']} sources={stats['source_count']} compat={stats['compat']} "
        f"needs_review={stats['needs_review']} blockers={len(stats['blockers'])}"
    )


@app.command()
def summary() -> None:
    """输出当前版本的可读摘要。"""
    init_db()
    release = store.current_release()
    if not release:
        typer.echo("还没有发版稿；先运行 seed --reset。")
        raise typer.Exit(code=1)
    stats = release["stats"]
    typer.echo(f"{release['version']} · {release['title']} · {release['status']} r{release['revision']}")
    typer.echo(f"来源 {stats['source_count']} → 改动 {stats['total']}（合并 {stats['merged_count']}）")
    typer.echo(f"用户可见 {stats['visible']}；兼容 {stats['compat']}；待补 {stats['needs_review']}；仅维护者 {stats['internal']}")
    for blocker in stats["blockers"]:
        typer.echo(f"BLOCKER {blocker}")


@app.command()
def export(out: Path = typer.Option(Path("examples"), "--out", help="导出目录")) -> None:
    """导出真实样例文件、ZIP 和 SHA256SUMS。"""
    init_db()
    release = store.current_release()
    if not release:
        typer.echo("还没有发版稿；先运行 seed --reset。")
        raise typer.Exit(code=1)
    target = Path(out)
    target.mkdir(parents=True, exist_ok=True)
    files, pack = export_pack(release, release["changes"], PRODUCT["name"])
    for name, content in files.items():
        if name != "SHA256SUMS.txt":
            (target / name).write_text(content, encoding="utf-8", newline="\n")
    (target / "release-pack.zip").write_bytes(pack)
    names = sorted([name for name in files if name != "SHA256SUMS.txt"] + ["release-pack.zip"])
    lines = []
    for name in names:
        data = (target / name).read_bytes()
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
    (target / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    stats = release_stats(release, release["changes"])
    typer.echo(f"exported={target} files={len(names) + 1} version={release['version']} changes={stats['total']} pack={len(pack)}")


if __name__ == "__main__":
    app()
