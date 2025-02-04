{
  imports = [ ];

  boot.loader.grub.enable = false;
  fileSystems."/".device = "nodev";

}
