{ ... }: 
{
  _class = "clan.service";
  manifest.name = "clan-core/desktop";
  manifest.description =
    "Provides a choice of desktop environments (KDE or GNOME).";

  roles.default = roles.kde; 
  roles.kde = {
    description = "A machine with the KDE desktop environment.";
    perInstance = 
    { settings, ... }:
    {
      nixosModule = 
        { config, ... }:
        {
          services.xserver.enable = true;
          services.displayManager.sddm.enable = true;
          services.displayManager.sddm.wayland.enable = true;
          services.desktopManager.plasma6.enable = true;
        };
    };
  };
  roles.gnome = {
    description = "A machine with the GNOME desktop environment.";
    perInstance = 
    { settings, ... }:
    {
      nixosModule = 
        { config, ... }:
        {
          services.xserver.enable = true;
          services.displayManager.gdm.enable = true;
          services.desktopManager.gnome.enable = true;
        };
    };
  };
}
