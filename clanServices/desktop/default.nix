{ ... }: 
let
  kde = {
    services.xserver.enable = true;
    services.displayManager.sddm.enable = true;
    services.displayManager.sddm.wayland.enable = true;
    services.desktopManager.plasma6.enable = true;
  };
  gnome = {
    services.xserver.enable = true;
    services.displayManager.gdm.enable = true;
    services.desktopManager.gnome.enable = true;
  };
in
{
  _class = "clan.service";
  manifest.name = "clan-core/desktop";
  manifest.description =
    "Provides a choice of desktop environments (KDE or GNOME).";

  roles.default = {
    description = "A machine with a desktop environment.";
    interface = 
      { lib, ... }: 
      {
        options.desktopEnvironment = lib.mkOption {
          type = lib.types.enum [ "kde" "gnome" ];
          default = "kde";
          description = ''
            Select the desktop environment to enable.
            Available options are "kde" for KDE Plasma 6 or "gnome" for GNOME.
          '';
        };
      };

    perInstance = 
    {
      settings,
      lib,
      ...
    }:
    {
      nixosModule = 
        { config, ... }:
        {
          imports = [
              (lib.mkIf (settings.desktopEnvironment == "kde") kde)
              (lib.mkIf (settings.desktopEnvironment == "gnome") gnome)
            ];
        };
    };
  };
}
