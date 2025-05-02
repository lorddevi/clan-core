#!/usr/bin/env python3
import argparse
import contextlib
import hashlib
import logging
import subprocess
import sys
import time
import traceback
import urllib.error  # Use standard library for HTTP errors
import urllib.request  # Use standard library for HTTP
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import libvirt

# NOTE: Assuming these imports exist in the user's environment
from vm_spawner.assets import get_cloud_asset
from vm_spawner.data import Provider
from vm_spawner.kvm.network import get_domain_ip_from_network
from vm_spawner.upload import upload

# --- Helper Functions (Mostly unchanged, but will use args) ---


def run_remote_command(host: str, command: list[str], timeout: int = 60) -> str | None:
    """Runs a command on the remote host via SSH."""
    ssh_cmd = [
        "ssh",  # Use iterable unpacking (RUF005 fix)
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=/dev/null",
        "-T",  # Disable pseudo-terminal allocation
        host,
        "--",
        *command,  # Unpack the command list here
    ]
    print(f"\nExecuting remote command via SSH:\n{' '.join(ssh_cmd)}")
    try:
        result = subprocess.run(
            ssh_cmd, check=True, capture_output=True, text=True, timeout=timeout
        )
        print("Remote command stdout:")
        print(result.stdout)
        if result.stderr:
            filtered_stderr = "\n".join(
                line
                for line in result.stderr.splitlines()
                if "Pseudo-terminal will not be allocated" not in line
            )
            if filtered_stderr.strip():
                print("Remote command stderr:")
                print(filtered_stderr)
    except subprocess.CalledProcessError as e:
        print("Error executing remote command:", file=sys.stderr)
        print(f"  Command: {' '.join(ssh_cmd)}", file=sys.stderr)
        print(f"  Return code: {e.returncode}", file=sys.stderr)
        print(f"  Stdout:\n{e.stdout}", file=sys.stderr)
        print(f"  Stderr:\n{e.stderr}", file=sys.stderr)
        return None
    except subprocess.TimeoutExpired:
        print(
            f"Error: Remote command timed out ({timeout}s): {' '.join(ssh_cmd)}",
            file=sys.stderr,
        )
        return None
    except Exception as e:
        print(
            f"An unexpected error occurred running remote command: {e}", file=sys.stderr
        )
        traceback.print_exc()
        return None
    else:  # Moved return to else block
        print("Remote command successful.")
        return result.stdout.strip()


def connect_libvirt(uri: str) -> libvirt.virConnect:
    """Connects to the libvirt daemon."""
    print(f"Connecting to libvirt at {uri}...")

    conn = libvirt.open(uri)
    if conn is None:
        msg = f"Failed to open connection to {uri}"
        raise RuntimeError(msg)
    print(
        f"Connected to: {conn.getHostname()} (Libvirt version: {conn.getLibVersion()})"
    )
    return conn


def get_group_id(host: str) -> str:
    """Gets the group ID of a specified group on the remote host."""
    group_id = run_remote_command(host, ["id", "-g"])
    assert group_id is not None, "Failed to get group ID from remote host."
    return group_id


def get_or_create_pool(
    conn: libvirt.virConnect,
    host: str,
    name: str,
    pool_type: str,
    target_path: Path,
) -> libvirt.virStoragePool | None:
    """Gets an existing storage pool or creates a new one using libvirt-python, with kvm group write permissions."""
    pool: libvirt.virStoragePool | None = None
    try:
        pool = conn.storagePoolLookupByName(name)
        print(f"Found existing storage pool '{name}'.")
        if not pool.isActive():
            print(f"Activating pool '{name}'...")
            pool.create(0)
    except libvirt.libvirtError as e:
        if e.get_error_code() == libvirt.VIR_ERR_NO_STORAGE_POOL:
            print(f"Storage pool '{name}' not found. Creating...")
            print(
                f"Attempting creation of pool directory '{target_path}' on remote host "
                "(may require permissions and parent directory to exist)..."
            )
            group_id = get_group_id(host)

            # Set mode to 0770 (rwx for owner and group), group to 'kvm'
            pool_xml_desc = f"""
            <pool type='{pool_type}'>
              <name>{name}</name>
              <target>
                <path>{target_path!s}</path>
                <permissions>
                  <mode>0770</mode>
                  <owner>0</owner>
                  <group>{group_id}</group>
                  <label>virt_image_t</label>
                </permissions>
              </target>
            </pool>
            """

            try:
                pool = conn.storagePoolDefineXML(pool_xml_desc, 0)
                if pool is None:
                    print(
                        f"Failed to define pool '{name}'. XML:\n{pool_xml_desc}",
                        file=sys.stderr,
                    )
                    return None
                try:
                    pool.build(0)
                    print(
                        f"Pool '{name}' built successfully (directory likely created/verified)."
                    )
                except libvirt.libvirtError as build_e:
                    print(
                        f"Warning: Failed to explicitly build pool '{name}' "
                        f"(may be harmless for '{pool_type}' type if path exists): {build_e}",
                        file=sys.stderr,
                    )
                pool.setAutostart(1)
                pool.create(0)  # Activate
                print(
                    f"Storage pool '{name}' created and activated at '{target_path}'."
                )
            except libvirt.libvirtError as create_e:
                print(f"Failed to create pool '{name}': {create_e}", file=sys.stderr)
                with contextlib.suppress(libvirt.libvirtError):
                    if pool:
                        pool.undefine()
                return None
        else:
            print(f"Error looking up pool '{name}': {e}", file=sys.stderr)
            return None

    if pool and not pool.isActive():
        try:
            print(f"Activating pool '{name}'...")
            pool.create(0)
        except libvirt.libvirtError as activate_e:
            print(f"Failed to activate pool '{name}': {activate_e}", file=sys.stderr)
            return None

    return pool


def download_file(url: str, destination: Path, checksum: str | None = None) -> bool:
    """
    Downloads a file from a URL to a destination path using urllib,
    optionally verifying its SHA256 checksum.
    """

    def verify_checksum(file_path: Path, expected_checksum: str) -> bool:
        """Calculates SHA256 hash of the file and compares it."""
        print(f"Verifying SHA256 checksum for {file_path}...")
        hasher = hashlib.sha256()
        try:
            with file_path.open("rb") as f:
                while True:
                    chunk = f.read(65536)  # Read in 64k chunks
                    if not chunk:
                        break
                    hasher.update(chunk)
            calculated_checksum = hasher.hexdigest()
            if calculated_checksum == expected_checksum.lower():  # Compare lower case
                print(f"Checksum OK: {calculated_checksum}")
                return True
            print(
                f"Checksum mismatch for {file_path}!",
                file=sys.stderr,
            )
            print(f"  Expected: {expected_checksum.lower()}", file=sys.stderr)
            print(f"  Got:      {calculated_checksum}", file=sys.stderr)
        except OSError as e:
            print(f"Error reading file {file_path} for checksum: {e}", file=sys.stderr)
            return False
        else:
            return False

    if destination.exists():
        print(f"File {destination} already exists.")
        if checksum:
            if verify_checksum(destination, checksum):
                print("Existing file checksum matches. Skipping download.")
                return True
            print("Existing file checksum mismatch. Re-downloading...")
            with contextlib.suppress(OSError):
                destination.unlink()  # Remove corrupted/wrong file
        else:
            print("No checksum provided, using existing file.")
            return True  # File exists, no checksum to verify

    print(f"Downloading {url} to {destination}...")
    try:
        # Ensure parent directory exists for download destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0"}
        )  # Basic user agent
        with (
            urllib.request.urlopen(req, timeout=300) as response,
            destination.open("wb") as f,
        ):
            if response.status >= 400:
                print(
                    f"\nError downloading file: HTTP Status {response.status} {response.reason}",
                    file=sys.stderr,
                )
                return False

            content_length_str = response.getheader("Content-Length")
            total_size = 0
            if content_length_str:
                with contextlib.suppress(ValueError, TypeError):
                    total_size = int(content_length_str)

            if total_size <= 0:
                print(
                    "\nWarning: Could not parse Content-Length header or it was zero.",
                    file=sys.stderr,
                )

            downloaded_size = 0
            start_time = time.time()
            chunk_size = 8192 * 4  # Slightly larger chunk
            while True:
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                downloaded_size += len(chunk)

                # Progress reporting
                percent_str = (
                    f" ({downloaded_size / total_size * 100:.1f}%)"
                    if total_size > 0
                    else ""
                )
                elapsed_time = time.time() - start_time
                speed = (
                    (downloaded_size / elapsed_time / 1024 / 1024)
                    if elapsed_time > 0
                    else 0.0
                )
                print(
                    f"\r  Downloaded {downloaded_size / 1024 / 1024:.2f}"
                    f"{f' / {total_size / 1024 / 1024:.2f}' if total_size > 0 else ''} MB"
                    f"{percent_str} at {speed:.2f} MB/s   ",
                    end="",
                    flush=True,
                )
            print("\nDownload complete.")

    except (urllib.error.HTTPError, urllib.error.URLError, OSError, Exception) as e:
        print(f"\nError during download/write to {destination}: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        if destination.exists():
            with contextlib.suppress(OSError):
                destination.unlink()  # Clean up potentially partial file
        return False

    # Verify checksum after download if provided
    if checksum:
        if not verify_checksum(destination, checksum):
            print(
                f"Deleting file {destination} due to checksum mismatch.",
                file=sys.stderr,
            )
            with contextlib.suppress(OSError):
                destination.unlink()
            return False

    return True


def ensure_volume_from_file(
    conn: libvirt.virConnect,
    pool: libvirt.virStoragePool,
    host: str,
    vol_name: str,
    source_file: Path,
    fmt: str,
    base_image_url: str,
    base_image_checksum: str | None,
) -> libvirt.virStorageVol | None:
    """
    Ensures a volume exists in the pool, creating/uploading it from a local file if needed.
    Used for uploading the downloaded base image.
    """
    pool_name = pool.name()
    vol: libvirt.virStorageVol | None = None

    try:
        vol = pool.storageVolLookupByName(vol_name)
        print(
            f"Found existing volume '{vol_name}' in pool '{pool_name}'. Path: {vol.path()}"
        )

    except libvirt.libvirtError as e:
        if e.get_error_code() != libvirt.VIR_ERR_NO_STORAGE_VOL:
            print(f"Error looking up volume '{vol_name}': {e}", file=sys.stderr)
            return None

        # 3. Download Base Image Locally (if needed)
        print(f"Ensuring base image is downloaded to {source_file}...")
        if not download_file(base_image_url, source_file, base_image_checksum):
            print(
                f"Failed to download or verify base image from {base_image_url}",
                file=sys.stderr,
            )
            return 1

        # Volume doesn't exist, proceed to create and upload
        print(
            f"Volume '{vol_name}' not found in pool '{pool_name}'. Creating and uploading from {source_file}..."
        )

        if not source_file.is_file():
            print(f"Error: Source file {source_file} not found!", file=sys.stderr)
            return None

        try:
            file_size_bytes = source_file.stat().st_size
            print(f"Source file size: {file_size_bytes} bytes")
            group_id = get_group_id(host)
            # We define the volume without a path, letting libvirt place it within the pool
            # target path automatically. This is generally more robust.
            vol_xml_desc = f"""
            <volume type='file'>
              <name>{vol_name}</name>
              <capacity unit='bytes'>{file_size_bytes}</capacity>
              <target>
                <format type='{fmt}'/>
                 <permissions>
                   <mode>0644</mode>
                   <owner>0</owner>
                   <group>{group_id}</group>
                 </permissions>
              </target>
            </volume>
            """
            print(f"Defining volume '{vol_name}' with XML:\n{vol_xml_desc}")
            vol = pool.createXML(vol_xml_desc, 0)  # Create the volume metadata
            if vol is None:
                print(
                    f"Failed to define volume '{vol_name}' in pool '{pool_name}'.",
                    file=sys.stderr,
                )
                return None

            print(
                f"Volume '{vol_name}' defined (Path: {vol.path()}). Uploading content..."
            )
            # Upload the content
            stream = conn.newStream(0)
            # Use vol.upload, offset 0, size=file_size_bytes, flags=0
            vol.upload(stream, 0, file_size_bytes, 0)

            uploaded_bytes = 0
            start_time = time.time()
            with source_file.open("rb") as f:
                while True:
                    chunk = f.read(1024 * 1024)  # 1MB chunk for upload
                    if not chunk:
                        break
                    ret = stream.send(chunk)
                    if ret == -1:
                        err = (
                            stream.SCRIPTCONTINUATION.finish()
                        )  # Try to get error details if possible
                        print(
                            f"Error during stream send for volume '{vol_name}'. Libvirt stream error details: {err}",
                            file=sys.stderr,
                        )
                        stream.abort()
                        # Attempt to clean up the partially created volume
                        with contextlib.suppress(libvirt.libvirtError):
                            if vol:
                                vol.delete(0)
                        return None
                    uploaded_bytes += len(chunk)
                    # Progress reporting for upload
                    elapsed_time = time.time() - start_time
                    speed = (
                        (uploaded_bytes / elapsed_time / 1024 / 1024)
                        if elapsed_time > 0
                        else 0.0
                    )
                    percent = (uploaded_bytes / file_size_bytes) * 100
                    print(
                        f"\r  Uploaded {uploaded_bytes / 1024 / 1024:.2f} / {file_size_bytes / 1024 / 1024:.2f} MB"
                        f" ({percent:.1f}%) at {speed:.2f} MB/s",
                        end="",
                        flush=True,
                    )

            ret = stream.finish()  # Finalize the stream
            if ret == -1:
                print(
                    f"\nError finishing stream for volume '{vol_name}'.",
                    file=sys.stderr,
                )
                # Attempt cleanup again
                with contextlib.suppress(libvirt.libvirtError):
                    if vol:
                        vol.delete(0)
                return None

            print(
                f"\nVolume '{vol_name}' created successfully in pool '{pool_name}'. Path: {vol.path()}"
            )

        except (libvirt.libvirtError, OSError) as create_e:
            print(
                f"\nFailed to create or upload volume '{vol_name}': {create_e}",
                file=sys.stderr,
            )
            traceback.print_exc(file=sys.stderr)
            # Attempt cleanup on failure
            with contextlib.suppress(libvirt.libvirtError):
                # Try lookup again in case it was defined but upload failed
                existing_vol = pool.storageVolLookupByName(vol_name)
                if existing_vol:
                    existing_vol.delete(0)
                    print(
                        f"Cleaned up volume '{vol_name}' after error.", file=sys.stderr
                    )
            return None
        else:
            return vol
    else:
        return vol


def install_domain_with_virt_install(
    conn: libvirt.virConnect,  # Still useful for pre-check
    name: str,
    memory_mb: int,
    vcpu: int,
    base_volume_name: str,  # Pass name now, as vol object might not be needed directly here
    pool_name: str,
    primary_network: str,
    isolated_network: str | None,  # Optional secondary network
    os_variant: str,
    user_data_path: Path,  # Path to local user-data file
    network_config_path: Path,  # Path to local network-config file
    remote_user_host: str,  # e.g., "user@host"
    remote_tmp_dir: Path,  # e.g., "/tmp" on remote
    libvirt_system_uri: str = "qemu:///system",  # URI for virt-install on remote
    extra_virt_install_args: list[str] | None = None,  # For flexibility
) -> bool:
    """Creates a domain using the virt-install command and its cloud-init features."""

    # 1. Check if domain already exists using libvirt connection
    try:
        domain = conn.lookupByName(name)
        state, _ = domain.state()
        state_str = (
            "running"
            if state == libvirt.VIR_DOMAIN_RUNNING
            else "defined but not running"
        )
        print(f"Domain '{name}' already exists ({state_str}). Skipping virt-install.")
    except libvirt.libvirtError as e:
        if e.get_error_code() == libvirt.VIR_ERR_NO_DOMAIN:
            print(f"Domain '{name}' not found. Proceeding with virt-install...")
        else:
            # Log other libvirt errors during lookup but proceed with install attempt
            print(
                f"Warning: Error looking up domain '{name}' (will attempt install anyway): {e}",
                file=sys.stderr,
            )
            # return False # Or decide to fail here if lookup errors are critical

    # 2. Define remote paths for cloud-init files
    remote_user_data_path = remote_tmp_dir / f"{name}-user-data.cfg"
    remote_network_config_path = remote_tmp_dir / f"{name}-network-config.cfg"

    # 3. Upload cloud-init files
    print(
        f"Uploading {user_data_path} to {remote_user_host}:{remote_user_data_path}..."
    )
    upload(remote_user_host, user_data_path, remote_user_data_path)

    print(
        f"Uploading {network_config_path} to {remote_user_host}:{remote_network_config_path}..."
    )
    upload(remote_user_host, network_config_path, remote_network_config_path)

    # 4. Construct virt-install command to run via SSH
    ssh_base_cmd = [
        "ssh",
        "-o",
        "StrictHostKeyChecking=no",  # Consider security implications
        "-o",
        "UserKnownHostsFile=/dev/null",  # Consider security implications
        remote_user_host,
        # Optional: Wrap virt-install in nix shell if needed
        "nix",
        "shell",
        "nixpkgs#virt-manager",
        "--command",
    ]

    virt_install_cmd = [
        "virt-install",
        f"--connect={libvirt_system_uri}",
        f"--name={name}",
        f"--memory={memory_mb}",
        f"--vcpus={vcpu}",
        # Reference base volume by pool/name
        f"--disk=vol={pool_name}/{base_volume_name},device=disk,bus=virtio",
        f"--network=network={primary_network},model=virtio",
    ]
    # Add isolated network if specified
    if isolated_network:
        virt_install_cmd.append(f"--network=network={isolated_network},model=virtio")

    virt_install_cmd.extend(
        [
            f"--os-variant={os_variant}",
            "--import",  # Import existing base disk image
            # Use virt-install's cloud-init flag pointing to remote paths
            f"--cloud-init=user-data={remote_user_data_path!s},network-config={remote_network_config_path!s}",
            "--graphics=none",  # Usually preferred for servers
            "--console=pty,target_type=serial",  # Serial console
            # "--console=pty,target_type=virtio", # Optional virtio console
            "--machine=q35",  # Or pc
            "--boot=hd",  # Boot from hard disk
            "--noautoconsole",  # Don't automatically connect to console
            "--check=disk_size=off",  # Needed for --import with cloud images often
            # Add other desired options e.g., video, rng
            "--video=qxl",
            "--rng=/dev/urandom,model=virtio",
            # "--debug", # Add for verbose virt-install output
        ]
    )

    # Add any extra user-provided args
    if extra_virt_install_args:
        virt_install_cmd.extend(extra_virt_install_args)

    full_cmd = ssh_base_cmd + virt_install_cmd

    print("\nExecuting virt-install command via SSH:")
    # Use shlex.quote for safer command printing/logging if needed
    print(" ".join(map(str, full_cmd)))  # Simple join for basic display

    # 5. Execute virt-install via SSH
    try:
        # Set a reasonable timeout
        timeout_seconds = 600  # 10 minutes
        result = subprocess.run(
            full_cmd,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
        print("\nvirt-install standard output:")
        print(result.stdout)
        if result.stderr:
            print("\nvirt-install standard error:")
            print(result.stderr, file=sys.stderr)
        print(f"\nDomain '{name}' installed successfully via virt-install.")

        # Optional: Clean up remote cloud-init files after successful install
        print("Cleaning up remote cloud-init files...")
        cleanup_cmd = [
            *ssh_base_cmd,
            "rm",
            "-f",
            str(remote_user_data_path),
            str(remote_network_config_path),
        ]
        subprocess.run(
            cleanup_cmd, capture_output=True, text=True, check=False
        )  # Best effort cleanup

    except subprocess.CalledProcessError as e:
        print(f"\nError executing virt-install for domain '{name}':", file=sys.stderr)
        print(f"Return code: {e.returncode}", file=sys.stderr)
        print("Standard Output:", file=sys.stderr)
        print(e.stdout, file=sys.stderr)
        print("Standard Error:", file=sys.stderr)
        print(e.stderr, file=sys.stderr)
        # Attempt cleanup of remote files even on failure
        print("Attempting cleanup of remote cloud-init files after failure...")
        cleanup_cmd = [
            *ssh_base_cmd,
            "rm",
            "-f",
            str(remote_user_data_path),
            str(remote_network_config_path),
        ]
        subprocess.run(cleanup_cmd, capture_output=True, text=True, check=False)
        return False
    except FileNotFoundError:
        # This error refers to the local 'ssh' command
        print(
            "\nError: 'ssh' command not found locally. Please ensure SSH client is installed.",
            file=sys.stderr,
        )
        return False
    except subprocess.TimeoutExpired:
        print(
            f"\nError: virt-install command timed out after {timeout_seconds} seconds.",
            file=sys.stderr,
        )
        # Attempt cleanup
        print("Attempting cleanup of remote cloud-init files after timeout...")
        cleanup_cmd = [
            *ssh_base_cmd,
            "rm",
            "-f",
            str(remote_user_data_path),
            str(remote_network_config_path),
        ]
        subprocess.run(cleanup_cmd, capture_output=True, text=True, check=False)
        return False
    except Exception as e:
        print(
            f"\nAn unexpected error occurred during virt-install execution: {e}",
            file=sys.stderr,
        )
        traceback.print_exc(file=sys.stderr)
        # Attempt cleanup
        print("Attempting cleanup of remote cloud-init files after unexpected error...")
        cleanup_cmd = [
            *ssh_base_cmd,
            "rm",
            "-f",
            str(remote_user_data_path),
            str(remote_network_config_path),
        ]
        subprocess.run(cleanup_cmd, capture_output=True, text=True, check=False)
        return False
    else:
        return True


# --- Argument Parsing ---
def parse_arguments() -> argparse.Namespace:
    """Parses minimal arguments needed for deploy_vm_auto."""

    parser = argparse.ArgumentParser(
        description="Deploy a KVM VM using deploy_vm_auto (cloud-init files required)."
    )
    subparsers = parser.add_subparsers(dest="subcommand")

    create_parser = subparsers.add_parser(
        "create", help="Create resources", aliases=["c"]
    )
    create_parser.add_argument(
        "--remote-user-host",
        type=str,
        default="kvm@clan.lol",
        help="Remote host address in user@hostname format for SSH and libvirt.",
        metavar="USER@HOST",
    )

    destroy_parser = subparsers.add_parser(
        "destroy", help="Destroy resources", aliases=["d"]
    )
    destroy_parser.add_argument("--remote-user-host", type=str, default="kvm@clan.lol")
    destroy_parser.add_argument(
        "--name",
        type=str,
        required=True,
        help="Name of the VM to destroy.",
        metavar="VM_NAME",
    )

    args = parser.parse_args()

    return args


def create_linked_clone_disk(
    storage_pool: libvirt.virStoragePool,
    remote_host: str,
    base_volume: libvirt.virStoragePool,
    clone_img_name: str,
) -> Path:
    remote_src = Path(base_volume.path())

    clone_disk_dir = remote_src.parent
    # Use the domain name for the clone disk name to avoid conflicts if reusing the base image name
    clone_disk_filename = (
        f"{clone_img_name}.qcow2"  # Assuming qcow2 format for the clone
    )
    remote_dst = clone_disk_dir / clone_disk_filename

    print(f"Base volume path: {remote_src}")
    print(f"Target clone disk path: {remote_dst}")
    # Check if clone disk already exists before trying to create
    check_disk_cmd = ["test", "-f", str(remote_dst)]
    # Run remote command without check=True to see if it exists (rc=0) or not (rc=1)
    print(f"Checking if remote clone disk exists: {' '.join(check_disk_cmd)}")
    check_result = subprocess.run(
        [
            "ssh",
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            "UserKnownHostsFile=/dev/null",
            "-T",
            remote_host,
            "--",
            *check_disk_cmd,
        ]
    )
    if check_result.returncode == 0:
        print(f"Remote clone disk {remote_dst} already exists. Skipping creation.")
    else:
        print("Remote clone disk does not exist. Creating...")
        qemu_img_cmd = [
            "qemu-img",
            "create",
            "-f",
            "qcow2",
            "-F",  # Specify backing file format
            "qcow2",  # Assuming backing file is also qcow2
            "-b",
            str(remote_src),  # Ensure remote_src is stringified
            str(remote_dst),
        ]
        if not run_remote_command(remote_host, qemu_img_cmd):
            print("Fatal: Failed to create remote linked clone disk.", file=sys.stderr)
            sys.exit(1)
        print("Refreshing pool after creating clone disk...")
        storage_pool.refresh(0)  # Refresh pool needed after external creation
    return remote_dst


@dataclass
class DeployVMConfig:
    # Add all arguments needed for deployment here, matching those from argparse
    remote_user_host: str
    libvirt_uri: str
    remote_tmp_dir: Path
    libvirt_remote_uri: str
    pool_name: str
    pool_type: str
    pool_path: Path
    base_image_url: str
    base_image_checksum: str | None
    base_image_vol_name: str
    base_image_format: str
    local_download_dir: Path
    domain_name: str
    memory_mb: int
    vcpu: int
    primary_network: str
    isolated_network: str
    os_variant: str
    user_data: Path
    network_config: Path
    virt_install_extra_args: list[str] | None


@dataclass
class VMConfig:
    name: str
    ip: str


def deploy_vm(cfg: DeployVMConfig) -> VMConfig:
    """
    Business logic for deploying a VM. Returns VMConfig on success, raises Exception on error.
    """
    conn: libvirt.virConnect | None = None
    storage_pool: libvirt.virStoragePool | None = None
    base_volume: libvirt.virStorageVol | None = None

    local_base_image_path = cfg.local_download_dir / Path(cfg.base_image_url).name

    try:
        # 1. Connect to Libvirt
        conn = connect_libvirt(cfg.libvirt_uri)

        # 2. Create/Get Storage Pool
        storage_pool = get_or_create_pool(
            conn, cfg.remote_user_host, cfg.pool_name, cfg.pool_type, cfg.pool_path
        )
        if not storage_pool:
            msg = f"Failed to get or create storage pool '{cfg.pool_name}'."
            raise RuntimeError(msg)

        # 4. Ensure Base Image Volume exists in Pool (Upload if necessary)
        print(
            f"Ensuring base volume '{cfg.base_image_vol_name}' exists in pool '{cfg.pool_name}'..."
        )
        base_volume = ensure_volume_from_file(
            conn,
            storage_pool,
            cfg.remote_user_host,
            cfg.base_image_vol_name,
            local_base_image_path,
            cfg.base_image_format,
            cfg.base_image_url,
            cfg.base_image_checksum,
        )
        if not base_volume:
            msg = f"Failed to ensure base volume '{cfg.base_image_vol_name}' exists in pool '{cfg.pool_name}'"
            raise RuntimeError(msg)

        # Get the remote path of the base volume
        cloned_qcow = create_linked_clone_disk(
            storage_pool=storage_pool,
            remote_host=cfg.remote_user_host,
            base_volume=base_volume,
            clone_img_name=cfg.domain_name,
        )

        # 5. Create Domain using virt-install with cloud-init files
        print(f"Attempting to install domain '{cfg.domain_name}'...")
        success = install_domain_with_virt_install(
            conn=conn,
            name=cfg.domain_name,
            memory_mb=cfg.memory_mb,
            vcpu=cfg.vcpu,
            base_volume_name=cloned_qcow.name,
            pool_name=storage_pool.name(),
            primary_network=cfg.primary_network,
            isolated_network=cfg.isolated_network,
            os_variant=cfg.os_variant,
            user_data_path=cfg.user_data,
            network_config_path=cfg.network_config,
            remote_user_host=cfg.remote_user_host,
            remote_tmp_dir=cfg.remote_tmp_dir,
            libvirt_system_uri=cfg.libvirt_remote_uri,
            extra_virt_install_args=cfg.virt_install_extra_args,
        )

        if not success:
            msg = f"Domain installation failed for '{cfg.domain_name}'."
            raise RuntimeError(msg)

        # --- Summary ---
        print("\n--- Summary ---")
        pool_info = "N/A"
        try:
            if storage_pool and storage_pool.isActive():
                p_info = storage_pool.info()
                pool_info = (
                    f"Name: {storage_pool.name()}, Type: {cfg.pool_type}, "
                    f"Path: {p_info[3]}, Active: Yes"
                )
            elif storage_pool:
                pool_info = f"Name: {storage_pool.name()}, Active: No"
            else:
                pool_info = f"Name: {cfg.pool_name} (Not Acquired)"
        except (AttributeError, IndexError, libvirt.libvirtError, TypeError) as info_e:
            print(f"Warning: Error getting pool info: {info_e}")
            pool_info = f"Name: {cfg.pool_name} (Error getting info)"
        print(f"Pool:      {pool_info}")

        vol_info = "N/A"
        try:
            if storage_pool and storage_pool.isActive() and not base_volume:
                base_volume = storage_pool.storageVolLookupByName(
                    cfg.base_image_vol_name
                )
            if base_volume:
                v_info = base_volume.info()
                vol_info = (
                    f"Name: {base_volume.name()}, Path: {base_volume.path()}, "
                    f"Capacity: {v_info[1] / 1024**3:.2f} GiB"
                )
            else:
                vol_info = f"Name: {cfg.base_image_vol_name} (Not Acquired/Found)"
        except libvirt.libvirtError as path_e:
            print(f"Warning: Error getting base vol info: {path_e}")
            vol_info = f"Name: {cfg.base_image_vol_name} (Error getting info: {path_e.get_error_message()})"
        print(f"Base Vol:  {vol_info}")

        # Check domain status after install attempt
        domain_status = "N/A"
        domain: libvirt.virDomain | None = None
        try:
            domain = conn.lookupByName(cfg.domain_name)
            state, reason = domain.state()
            state_str = {
                libvirt.VIR_DOMAIN_NOSTATE: "NOSTATE",
                libvirt.VIR_DOMAIN_RUNNING: "RUNNING",
                libvirt.VIR_DOMAIN_BLOCKED: "BLOCKED",
                libvirt.VIR_DOMAIN_PAUSED: "PAUSED",
                libvirt.VIR_DOMAIN_SHUTDOWN: "SHUTDOWN",
                libvirt.VIR_DOMAIN_SHUTOFF: "SHUTOFF",
                libvirt.VIR_DOMAIN_CRASHED: "CRASHED",
                libvirt.VIR_DOMAIN_PMSUSPENDED: "PMSUSPENDED",
            }.get(state, f"UNKNOWN ({state})")
            domain_id = domain.ID() if state == libvirt.VIR_DOMAIN_RUNNING else "-"
            domain_status = (
                f"Name: {cfg.domain_name}, State: {state_str}, ID: {domain_id}"
            )
        except libvirt.libvirtError as state_e:
            if state_e.get_error_code() == libvirt.VIR_ERR_NO_DOMAIN:
                domain_status = f"Name: {cfg.domain_name} (Not Found/Install Failed?)"
            else:
                print(f"Warning: Error getting domain state: {state_e}")
                domain_status = f"Name: {cfg.domain_name} (Error getting state: {state_e.get_error_message()})"
        print(f"Domain:    {domain_status}")

        print("\nScript finished successfully.")

        ip = get_domain_ip_from_network(
            conn=conn,
            domain_name=cfg.domain_name,
            network_name=cfg.isolated_network,
            verbose=True,
        )
        print(f"VM IP: {ip}")

        if not ip:
            msg = f"Failed to determine IP address for VM '{cfg.domain_name}'."
            raise RuntimeError(msg)

        return VMConfig(name=cfg.domain_name, ip=ip)

    except KeyboardInterrupt:
        print("\nOperation cancelled by user.", file=sys.stderr)
        raise
    except Exception as e:
        print(f"\nAn unexpected error occurred in main execution: {e}", file=sys.stderr)
        traceback.print_exc()
        raise
    finally:
        if conn:
            try:
                conn.close()
                print("Disconnected from libvirt.")
            except libvirt.libvirtError as close_e:
                print(f"Error during libvirt disconnect: {close_e}", file=sys.stderr)


def create_remote_tmp_dir(remote_user_host: str) -> Path:
    remote_tmp = run_remote_command(
        remote_user_host,
        ["mktemp", "-d", "/tmp/vm_spawner.XXXXXXXX"],
    )
    if not remote_tmp:
        print("Error: Failed to create remote temporary directory", file=sys.stderr)
        sys.exit(1)
    return Path(remote_tmp)


from tempfile import TemporaryDirectory
from uuid import uuid4


def deploy_vm_auto(host: str) -> VMConfig:
    vm_name = f"ubuntu-{uuid4()}"
    default_user_data = get_cloud_asset(Provider.KVM, "cloud_init.cfg")
    default_network_config = get_cloud_asset(Provider.KVM, "network_config.cfg")

    with TemporaryDirectory() as local_tmp_dir:
        cfg = DeployVMConfig(
            remote_user_host=host,
            libvirt_uri=f"qemu+ssh://{host}/system",
            remote_tmp_dir=create_remote_tmp_dir(host),
            libvirt_remote_uri="qemu:///system",
            pool_name="ubuntu_pool_py",
            pool_type="dir",
            pool_path=Path("/var/lib/libvirt/images/ubuntu-pool-py"),
            base_image_url="https://cloud-images.ubuntu.com/minimal/releases/noble/release/ubuntu-24.04-minimal-cloudimg-amd64.img",
            base_image_checksum="a8e8b39f8c76d51cdf1544b71d5096b0df22a2ef3576d8cbfcbf7351df10602e",
            base_image_vol_name="ubuntu-24.04-minimal-cloudimg-amd64.qcow2",
            base_image_format="qcow2",
            local_download_dir=Path(local_tmp_dir),
            domain_name=vm_name,
            memory_mb=2048,
            vcpu=2,
            primary_network="default",
            isolated_network="isolated",
            os_variant="ubuntu24.04",
            user_data=default_user_data,
            network_config=default_network_config,
            virt_install_extra_args=None,
        )
        vm = deploy_vm(cfg)
        return vm


def delete_vm(host: str, domain_name: str) -> None:
    """
    Connects to libvirt, deletes the specified domain (VM), and attempts
    to delete its associated storage volumes managed by libvirt.

    Args:
        libvirt_uri: The connection URI for libvirt (e.g., "qemu:///system",
                     "qemu+ssh://user@host/system").
        domain_name: The name of the domain (VM) to delete.

    Returns:
        None. Prints status messages and errors to standard output/error
              or via the logging module.

    Raises:
        libvirt.libvirtError: If connection fails or critical libvirt
                              operations encounter unexpected errors (other
                              than expected 'not found' errors during cleanup).
        Exception: For non-libvirt related errors (e.g., XML parsing).
    """
    libvirt_uri = f"qemu+ssh://{host}/system"
    conn = None
    dom = None
    disk_paths = []

    try:
        logging.info(f"Attempting to connect to libvirt URI: {libvirt_uri}")
        conn = libvirt.open(libvirt_uri)
        if conn is None:
            logging.error(f"Failed to open connection to {libvirt_uri}")
            # Raising here as connection is fundamental
            msg = f"Failed to connect to {libvirt_uri}"
            raise libvirt.libvirtError(msg)
        logging.info("Successfully connected to libvirt.")

        # --- 1. Find the Domain ---
        try:
            logging.info(f"Looking up domain: {domain_name}")
            dom = conn.lookupByName(domain_name)
            logging.info(f"Domain {domain_name} found.")
        except libvirt.libvirtError as e:
            err_code = e.get_error_code()
            if err_code == libvirt.VIR_ERR_NO_DOMAIN:
                logging.warning(
                    f"Domain {domain_name} not found. Assuming already deleted or never existed."
                )
                # Nothing more to do for the domain itself
                return  # Exit function early
            logging.error(f"Error looking up domain {domain_name}: {e}")
            raise  # Reraise unexpected libvirt errors

        # --- 2. Ensure Domain is Not Running ---
        if dom.isActive():
            logging.info(
                f"Domain {domain_name} is running or paused. Attempting to destroy..."
            )
            try:
                dom.destroy()  # Force stop
                # Optional: Add a small delay to allow resources to release
                time.sleep(2)
                logging.info(f"Domain {domain_name} destroyed.")
            except libvirt.libvirtError as e:
                logging.error(f"Failed to destroy domain {domain_name}: {e}")
                # Decide if you want to proceed. If destroy fails, undefine might also fail.
                # Reraising might be appropriate here depending on desired behavior.
                raise

        # --- 3. Get Disk Information BEFORE Undefining ---
        try:
            logging.info(
                f"Retrieving XML description for domain {domain_name} to find disks."
            )
            xml_desc = dom.XMLDesc(0)
            root = ET.fromstring(xml_desc)
            devices = root.find("devices")
            if devices is not None:
                for disk in devices.findall("disk"):
                    disk_type = disk.get("type")
                    # We are interested in file or block based disks managed by libvirt pools
                    if disk_type in ["file", "block"]:
                        source = disk.find("source")
                        if source is not None:
                            path = source.get("file") or source.get("dev")
                            if path:
                                logging.info(f"Found potential disk path: {path}")
                                disk_paths.append(path)
                            else:
                                logging.warning(
                                    "Disk entry found without a 'file' or 'dev' source attribute."
                                )
                    elif disk_type:
                        logging.info(
                            f"Ignoring disk type '{disk_type}' as it's not 'file' or 'block'."
                        )

        except Exception as e:
            # Catch XML parsing errors or other unexpected issues
            logging.error(f"Error parsing XML or finding disks for {domain_name}: {e}")
            # Continue to undefine the VM, but disk deletion might be incomplete

        # --- 4. Undefine (Delete) the Domain ---
        try:
            logging.info(f"Attempting to undefine domain {domain_name}...")
            # Flags can be added, e.g., VIR_DOMAIN_UNDEFINE_MANAGED_SAVE
            # to remove managed save state files if they exist.
            # VIR_DOMAIN_UNDEFINE_SNAPSHOTS_METADATA to remove snapshot metadata (if any)
            # VIR_DOMAIN_UNDEFINE_NVRAM to remove NVRAM/pflash files
            flags = (
                libvirt.VIR_DOMAIN_UNDEFINE_MANAGED_SAVE
                | libvirt.VIR_DOMAIN_UNDEFINE_SNAPSHOTS_METADATA
                | libvirt.VIR_DOMAIN_UNDEFINE_NVRAM
            )
            dom.undefineFlags(flags)
            # Or simply: dom.undefine() if you don't need specific flag handling
            logging.info(f"Domain {domain_name} undefined successfully.")
            dom = None  # Domain object is now invalid
        except libvirt.libvirtError as e:
            logging.error(f"Failed to undefine domain {domain_name}: {e}")
            # Reraise as this is a core part of the deletion
            raise

        # --- 5. Delete Associated Storage Volumes ---
        if not disk_paths:
            logging.info(
                "No disk paths found in the domain's XML or disks were not file/block type."
            )
        else:
            logging.info(
                f"Attempting to delete {len(disk_paths)} associated storage volume(s)..."
            )
            for path in disk_paths:
                logging.info(
                    f"Attempting to find and delete storage volume for path: {path}"
                )
                try:
                    # Try to find the storage volume by its path
                    vol = conn.storageVolLookupByPath(path)
                    if vol:
                        vol_name = vol.name()
                        pool = vol.storagePoolLookupByVolume()
                        pool_name = pool.name() if pool else "Unknown Pool"
                        logging.info(
                            f"Found storage volume '{vol_name}' in pool '{pool_name}' for path '{path}'."
                        )
                        try:
                            # Delete the volume. Flag 0 means no special options.
                            # Use libvirt.VIR_STORAGE_VOL_DELETE_WITH_SNAPSHOTS if needed
                            vol.delete(0)
                            logging.info(
                                f"Successfully deleted storage volume: {path} (Name: {vol_name})"
                            )
                        except libvirt.libvirtError as e_del:
                            logging.error(
                                f"Failed to delete storage volume {path} (Name: {vol_name}): {e_del}"
                            )
                            # Decide whether to continue or raise. Often best to log and continue cleanup.
                    else:
                        # This can happen if the path was not actually a libvirt volume
                        logging.warning(
                            f"Could not find a libvirt storage volume matching path: {path}. It might not be managed by libvirt or was already deleted."
                        )

                except libvirt.libvirtError as e_lookup:
                    # Specifically catch the error if the volume doesn't exist
                    err_code = e_lookup.get_error_code()
                    if err_code == libvirt.VIR_ERR_NO_STORAGE_VOL:
                        logging.warning(
                            f"Storage volume for path {path} not found. Assuming already deleted or not managed by libvirt."
                        )
                    else:
                        logging.error(
                            f"Error looking up storage volume for path {path}: {e_lookup}"
                        )
                        # Log other lookup errors but continue trying to delete other disks

    except libvirt.libvirtError as e:
        logging.error(f"A libvirt error occurred: {e}")
        # Reraise the exception to signal failure to the caller
        raise
    except Exception as e:
        logging.error(f"An unexpected non-libvirt error occurred: {e}")
        # Reraise the exception
        raise
    finally:
        # --- 6. Close Connection ---
        if dom is not None:
            # This should ideally not be needed if undefine worked, but as a safety net
            try:
                # If domain object still exists (e.g., undefine failed), release it
                # Note: This doesn't free the domain in libvirt, just the Python object reference
                pass  # dom object becomes invalid after undefine anyway
            except Exception:
                pass  # Ignore errors during cleanup release
        if conn is not None:
            try:
                conn.close()
                logging.info("Libvirt connection closed.")
            except libvirt.libvirtError as e:
                logging.error(f"Error closing libvirt connection: {e}")


# --- Main Execution Logic ---
def main() -> None:
    args = parse_arguments()

    if args.subcommand == "create":
        # Convert argparse.Namespace to DeployVMConfig dataclass
        cfg = deploy_vm_auto(host=args.remote_user_host)
        print(f"VM deployed successfully. {cfg}")
    elif args.subcommand == "destroy":
        # Delete the VM
        delete_vm(
            host=args.remote_user_host,
            domain_name=args.name,
        )
    else:
        print("Invalid subcommand. Use 'create' or 'destroy'.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
