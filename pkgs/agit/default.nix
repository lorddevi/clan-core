{
  bash,
  callPackage,
  coreutils,
  git,
  lib,
  nix,
  openssh,
  tea,
  ...
}:
let
  writers = callPackage ../builders/script-writers.nix { };
in
writers.writePython3Bin "agit" {
  flakeIgnore = [
    "E501"
  ];
  makeWrapperArgs = [
    "--prefix"
    "PATH"
    ":"
    (lib.makeBinPath [
      bash
      coreutils
      git
      nix
      openssh
      tea
    ])
  ];
} ./agit.py
