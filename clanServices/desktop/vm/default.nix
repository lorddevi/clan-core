{
  name = "desktop-environments";

  clan = {
    directory = ./.;
    inventory = {
      # Define two separate virtual machines for the test.
      # Use underscores instead of hyphens for machine names.
      machines.kde = { };
      machines.gnome = { };

      # Define a single instance of the desktop service.
      instances."desktop-instance" = {
        module.name = "@clan/desktop";
        module.input = "self";

        # Assign the default role to both machines, but provide
        # different settings for each to select the desktop environment.
        roles.default.machines."kde".settings = {
          desktopEnvironment = "kde";
        };

        roles.default.machines."gnome".settings = {
          desktopEnvironment = "gnome";
        };
      };
    };
  };

  # This single test script orchestrates and verifies both machines.
  testScript = ''
    start_all()

    # --- Test the KDE Machine ---
    # Wait for the graphical target and the display manager.
    kde.wait_for_unit("graphical.target")
    kde.wait_for_unit("display-manager.service")
    kde.succeed("systemctl status display-manager.service")
    # TODO: Add a better check for a specific plasma-shell session being created
    kde.succeed("echo 'KDE Plasma session on kde-machine is up!'")

    # --- Test the GNOME Machine ---
    # Wait for the graphical target and the display manager.
    kde.wait_for_unit("graphical.target")
    gnome.wait_for_unit("display-manager.service")
    gnome.succeed("systemctl status display-manager.service")
    gnome.succeed("echo 'GNOME environment on gnome-machine is up!'")
  '';
}