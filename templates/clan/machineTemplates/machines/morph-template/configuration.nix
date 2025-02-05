{ modulesPath, ... }:
{

  imports = [
    (modulesPath + "/testing/test-instrumentation.nix") # we need these 2 modules always to be able to run the tests
    (modulesPath + "/profiles/qemu-guest.nix")
    (modulesPath + "/profiles/minimal.nix")
  ];

  boot.loader.grub.enable = false;
  fileSystems."/".device = "nodev";
  hardware.graphics.enable = false;
  documentation.nixos.enable = false;

}
