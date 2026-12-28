import pytest

from ztconflo import Exit, sources
from ztconflo.rootfs import RELEASE_GADGET_SH
from ztconflo.runner import Runner


def test_dependencies_come_first_and_once():
    assert sources.order(["tqftpserv", "rmtfs"]) == ["qrtr", "tqftpserv", "rmtfs"]
    assert sources.order([]) == []


def test_unknown_recipe_stops():
    with pytest.raises(Exit):
        sources.order(["pd-mapper"])


def test_meson_tools_are_added_and_removed_around_the_build():
    s = sources.script(sources.order(["rmtfs", "tqftpserv"]))
    assert s.index("pacman -S") < s.index("--- qrtr") < s.index("--- rmtfs") < s.index("pacman -Rns")
    assert "-Dqrtr-ns=disabled" in s and "make prefix=/usr install" in s
    assert s.rstrip().endswith(f"rm -rf {sources.IN_ROOT}")


def test_every_recipe_is_pinned_to_a_commit():
    for r in sources.RECIPES.values():
        assert len(r.commit) == 40 and r.tag


def test_dry_run_plans_the_chroot_build(tmp_path):
    run = Runner(dry_run=True, log=lambda _: None)
    sources.build(run, tmp_path, ["rmtfs"])
    assert any(c[-3:-1] == ["/bin/bash", "-euc"] for c in run.commands)


def test_gadget_release_spares_zboot():
    assert '= zboot ] && continue' in RELEASE_GADGET_SH


def test_root_is_a_mount_point_while_pacman_runs(tmp_path):
    from ztconflo.rootfs import mounted
    run = Runner(dry_run=True, log=lambda _: None)
    with mounted(run, tmp_path):
        sources.build(run, tmp_path, ["rmtfs"])
    flat = [" ".join(c) for c in run.commands]
    assert "mount --bind" in flat[0] and flat[-1].endswith(f"umount {tmp_path}")


def test_a_failing_recipe_stops_the_build():
    # bash -e ignores a failure inside an && list; recipes must not use one
    s = sources.script(sources.order(list(sources.RECIPES)))
    assert "&&" not in s
    import subprocess
    r = subprocess.run(["bash", "-euc", "false\necho after"], capture_output=True, text=True)
    assert r.returncode != 0 and "after" not in r.stdout


def test_bootmac_is_pinned_and_needs_nothing_else():
    r = sources.RECIPES["bootmac"]
    assert r.tag == "v0.7.1" and r.after == () and "-Dsystemd_units=true" in r.script


def test_sensor_files_reach_the_root_when_the_phone_has_them(tmp_path):
    from ztconflo import rootfs
    root = tmp_path / "root"
    for phone, has in (("with", True), ("without", False)):
        tree = tmp_path / phone
        (tree / "usr/share/qcom" if has else tree).mkdir(parents=True)
        run = Runner(dry_run=True, log=lambda _: None)
        rootfs.kernel_side(run, root, tree)
        assert any(f"{root}/usr/share/qcom" in " ".join(map(str, c)) for c in run.commands) == has


def test_existing_user_still_gets_the_device_groups(tmp_path):
    from ztconflo import rootfs
    run = Runner(dry_run=True, log=lambda _: None)
    rootfs.configure(run, tmp_path, {"device": {"codename": "x"}, "userspace": {}}, None)
    script = run.commands[-1][-1]
    assert 'for g in wheel video input audio' in script and 'usermod -aG "$g" alarm' in script
