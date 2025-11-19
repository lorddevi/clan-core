from pathlib import Path

import pytest

from clan_lib.ssh.remote import Remote
from clan_lib.ssh.upload import upload


@pytest.mark.with_core
def test_upload_single_file(
    temporary_home: Path,
    hosts: list[Remote],
) -> None:
    host = hosts[0]

    src_file = temporary_home / "test.txt"
    src_file.write_text("test")
    dest_file = temporary_home / "test_dest.txt"
    with host.host_connection() as host:
        upload(host, src_file, dest_file)

    assert dest_file.exists()
    assert dest_file.read_text() == "test"


@pytest.mark.with_core
def test_upload_symlink_to_file(
    temporary_home: Path,
    hosts: list[Remote],
) -> None:
    """Test that symlinks to files are preserved as symlinks."""
    host = hosts[0]

    # Create a source file and a symlink to it
    src_file = temporary_home / "source.txt"
    src_file.write_text("test content")
    symlink = temporary_home / "link_to_file.txt"
    symlink.symlink_to(src_file)

    # Upload the symlink
    dest_file = temporary_home / "dest_link.txt"
    with host.host_connection() as host:
        upload(host, symlink, dest_file)

    # Verify the symlink was preserved
    assert dest_file.is_symlink()
    assert dest_file.read_text() == "test content"


@pytest.mark.with_core
def test_upload_symlink_to_dir(
    temporary_home: Path,
    hosts: list[Remote],
) -> None:
    """Test that symlinks to directories are preserved as symlinks."""
    host = hosts[0]

    # Create a directory and a symlink to it
    src_dir = temporary_home / "source_dir"
    src_dir.mkdir()
    (src_dir / "file.txt").write_text("content")

    symlink = temporary_home / "link_to_dir"
    symlink.symlink_to(src_dir)

    # Upload the symlink
    dest_link = temporary_home / "dest_link"
    with host.host_connection() as host:
        upload(host, symlink, dest_link)

    # Verify the symlink was preserved
    assert dest_link.is_symlink()
    assert dest_link.is_dir()


@pytest.mark.with_core
def test_upload_directory_with_symlinks(
    temporary_home: Path,
    hosts: list[Remote],
) -> None:
    """Test that directories containing symlinks are uploaded correctly."""
    host = hosts[0]

    # Create a directory structure with symlinks
    src_dir = temporary_home / "source_dir"
    src_dir.mkdir()
    (src_dir / "regular_file.txt").write_text("regular content")

    # Create a target for symlinks
    target_file = temporary_home / "target.txt"
    target_file.write_text("target content")

    # Create a symlink inside the directory
    symlink = src_dir / "link_to_file"
    symlink.symlink_to(target_file)

    # Upload the directory
    dest_dir = temporary_home / "dest_dir"
    with host.host_connection() as host:
        upload(host, src_dir, dest_dir)

    # Verify both regular file and symlink were uploaded
    assert (dest_dir / "regular_file.txt").exists()
    assert (dest_dir / "regular_file.txt").read_text() == "regular content"
    assert (dest_dir / "link_to_file").is_symlink()
    # Note: The symlink target is relative, so it should point to the same location
    assert (dest_dir / "link_to_file").readlink() == target_file
