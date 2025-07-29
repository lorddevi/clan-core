"""
Tests for clan directory utilities.

These tests verify that the directory resolution functions work correctly
and respect the clan.directory configuration option.
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch

from clan_lib.dirs import (
    get_clan_dir,
    get_vars_dir,
    get_sops_dir,
    get_vars_machine_dir,
    get_vars_generator_dir,
    machines_dir,
)
from clan_lib.flake import Flake


@pytest.fixture
def mock_flake():
    """Create a mock flake for testing."""
    flake = Mock(spec=Flake)
    flake.path = Path("/test/flake")
    flake.is_local = True
    return flake


class TestDirectoryUtilities:
    """Test the directory utility functions."""

    def test_get_clan_dir_default(self, mock_flake):
        """Test get_clan_dir with default configuration."""
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "")

            result = get_clan_dir(mock_flake)

            assert result == mock_flake.path
            mock_get_dirs.assert_called_once_with(mock_flake)

    def test_get_clan_dir_custom(self, mock_flake):
        """Test get_clan_dir with custom directory configuration."""
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "custom-config")

            result = get_clan_dir(mock_flake)

            expected = mock_flake.path / "custom-config"
            assert result == expected
            mock_get_dirs.assert_called_once_with(mock_flake)

    def test_get_vars_dir(self, mock_flake):
        """Test get_vars_dir function."""
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "custom-dir")

            result = get_vars_dir(mock_flake)

            expected = mock_flake.path / "custom-dir" / "vars"
            assert result == expected

    def test_get_sops_dir(self, mock_flake):
        """Test get_sops_dir function."""
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "")

            result = get_sops_dir(mock_flake)

            expected = mock_flake.path / "sops"
            assert result == expected

    def test_get_vars_machine_dir(self, mock_flake):
        """Test get_vars_machine_dir function."""
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "custom-dir")

            result = get_vars_machine_dir(mock_flake, "test-machine")

            expected = mock_flake.path / "custom-dir" / "vars" / "per-machine" / "test-machine"
            assert result == expected

    def test_get_vars_generator_dir_machine_specific(self, mock_flake):
        """Test get_vars_generator_dir for machine-specific variables."""
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "")

            result = get_vars_generator_dir(
                mock_flake, "test-machine", "my-gen", "my-var", shared=False
            )

            expected = mock_flake.path / "vars" / "per-machine" / "test-machine" / "my-gen" / "my-var"
            assert result == expected

    def test_get_vars_generator_dir_shared(self, mock_flake):
        """Test get_vars_generator_dir for shared variables."""
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "custom-dir")

            result = get_vars_generator_dir(
                mock_flake, None, "my-gen", "my-var", shared=True
            )

            expected = mock_flake.path / "custom-dir" / "vars" / "shared" / "my-gen" / "my-var"
            assert result == expected

    def test_get_vars_generator_dir_no_machine_error(self, mock_flake):
        """Test get_vars_generator_dir raises error when machine is None for non-shared vars."""
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "")

            with pytest.raises(ValueError, match="Machine name is required for non-shared variables"):
                get_vars_generator_dir(mock_flake, None, "my-gen", "my-var", shared=False)

    def test_machines_dir_local_flake(self, mock_flake):
        """Test machines_dir function with local flake."""
        mock_flake.is_local = True
        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "custom-dir")

            result = machines_dir(mock_flake)

            expected = mock_flake.path / "custom-dir" / "machines"
            assert result == expected

    def test_machines_dir_non_local_flake(self, mock_flake):
        """Test machines_dir function with non-local flake."""
        mock_flake.is_local = False
        mock_flake.store_path = "/nix/store/abc123-flake"

        result = machines_dir(mock_flake)

        expected = Path("/nix/store/abc123-flake") / "machines"
        assert result == expected


class TestIntegrationWithRealPaths:
    """Integration tests with real Path objects."""

    def test_real_paths(self, tmp_path):
        """Test with real Path objects to ensure path operations work correctly."""
        flake_path = tmp_path / "test-flake"
        flake_path.mkdir()

        mock_flake = Mock(spec=Flake)
        mock_flake.path = flake_path
        mock_flake.is_local = True

        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "custom-config")

            # Test various directory functions
            assert get_clan_dir(mock_flake) == flake_path / "custom-config"
            assert get_vars_dir(mock_flake) == flake_path / "custom-config" / "vars"
            assert get_sops_dir(mock_flake) == flake_path / "custom-config" / "sops"
            assert machines_dir(mock_flake) == flake_path / "custom-config" / "machines"

            # Test machine-specific directories
            machine_vars = get_vars_machine_dir(mock_flake, "test-machine")
            expected = flake_path / "custom-config" / "vars" / "per-machine" / "test-machine"
            assert machine_vars == expected

            # Test generator directories
            gen_dir = get_vars_generator_dir(mock_flake, "test-machine", "gen", "var", shared=False)
            expected = flake_path / "custom-config" / "vars" / "per-machine" / "test-machine" / "gen" / "var"
            assert gen_dir == expected

            # Test shared generator directories
            shared_gen_dir = get_vars_generator_dir(mock_flake, None, "gen", "var", shared=True)
            expected = flake_path / "custom-config" / "vars" / "shared" / "gen" / "var"
            assert shared_gen_dir == expected

    def test_empty_computed_dir(self, tmp_path):
        """Test behavior when computed directory is empty (default case)."""
        flake_path = tmp_path / "test-flake"
        flake_path.mkdir()

        mock_flake = Mock(spec=Flake)
        mock_flake.path = flake_path
        mock_flake.is_local = True

        with patch("clan_lib.api.directory.get_clan_directories") as mock_get_dirs:
            mock_get_dirs.return_value = ("source", "")

            # Should use flake.path directly when computed_dir is empty
            assert get_clan_dir(mock_flake) == flake_path
            assert get_vars_dir(mock_flake) == flake_path / "vars"
            assert get_sops_dir(mock_flake) == flake_path / "sops"
            assert machines_dir(mock_flake) == flake_path / "machines"


class TestErrorHandling:
    """Test error handling in directory utilities."""

    def test_machines_dir_no_store_path(self, mock_flake):
        """Test machines_dir raises assertion error when store_path is None."""
        mock_flake.is_local = False
        mock_flake.store_path = None

        with pytest.raises(AssertionError, match="Invalid flake object"):
            machines_dir(mock_flake)

    def test_directory_import_error_handling(self, mock_flake):
        """Test graceful handling when get_clan_directories import fails."""
        with patch("clan_lib.api.directory.get_clan_directories", side_effect=ImportError("Module not found")):
            with pytest.raises(ImportError):
                get_clan_dir(mock_flake)
