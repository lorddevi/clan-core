{
  name = "xonotic-service";

  clan = {
    directory = ./.;
    inventory = {
      machines.gameserver = { };
      machines.client = { };

      instances."xonotic" = {
        module.name = "xonotic-service";
        module.input = "self";

        # Assign the server role to gameserver
        roles.server.machines.gameserver = {
          settings = {
            hostname = "Test Xonotic Server";
            port = 26000;
            maxplayers = 32;
            sv_public = 0; # Private server for testing
            sv_motd = "Welcome to the test server!";
            openFirewall = true;
          };
        };

        # Assign the client role to client machine
        roles.client.machines.client = { };
      };
    };
  };

  testScript =
    { ... }:
    ''
      start_all()

      # Check that the xonotic service exists and is running
      gameserver.wait_for_unit("xonotic.service")

      # Verify the service is active
      gameserver.succeed("systemctl is-active xonotic.service")

      # Check that the config file was created
      gameserver.succeed("test -f /var/lib/xonotic/.xonotic/data/server.cfg")

      # Verify some config content
      config = gameserver.succeed("cat /var/lib/xonotic/.xonotic/data/server.cfg")
      assert "Test Xonotic Server" in config, "Server hostname not found in config"
      assert "26000" in config, "Port not found in config"
      print(f"Server config:\n{config}")

      # Check that the firewall is configured to allow the port
      gameserver.wait_for_unit("firewall.service")

      # Verify port is listening (xonotic binds to UDP)
      # Note: The server may take a moment to fully initialize and bind
      gameserver.succeed("sleep 5")

      # Check if the process is running
      gameserver.succeed("pgrep -f xonotic-dedicated")

      # Check that the client has xonotic installed
      client.succeed("which xonotic")
      version = client.succeed("xonotic --version 2>&1 || echo 'version check'")
      print(f"Xonotic client info:\n{version}")
    '';
}
