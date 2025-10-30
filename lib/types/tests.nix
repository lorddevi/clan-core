{ lib, clanLib, ... }:
{
  unique = import ./unique_tests.nix { inherit lib clanLib; };
  record = import ./record_tests.nix { inherit lib clanLib; };
}
