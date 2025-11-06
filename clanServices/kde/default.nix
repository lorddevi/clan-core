{ ... }:
{
  _class = "clan.service";
  manifest.name = "clan-core/kde";
  manifest.description = "Sets up a graphical desktop environment";
  manifest.categories = [ "Desktop" ];
  manifest.readme = builtins.readFile ./README.md;

  roles.default = {
    description = "KDE/Plasma (wayland): Full-featured desktop environment with modern Qt-based interface";

    perInstance =
      { ... }:
      {
        nixosModule =
          { config, ... }:
          {
            services = {
              displayManager.sddm.enable = true;
              displayManager.sddm.wayland.enable = true;
              displayManager.defaultSession = "plasma";
              displayManager.autoLogin = {
                enable = true;
                user = config.clan.core.settings.machine.name;
              };
              desktopManager.plasma6.enable = true;
            };
          };
      };
  };
}
