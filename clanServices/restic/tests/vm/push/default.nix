{
  pkgs,
  ...
}:
{
  name = "service-restic-push";

  clan = {
    test.useContainers = false;

    directory = ./.;
    inventory = {
      machines.server = { };
      machines.client = { };
      machines.admin = { };

      instances."test" = {
        module.name = "restic";
        module.input = "self";

        roles.server.machines.server.settings = {
          pullBackupClients.client = { };
        };

        roles.client.machines.client.settings = {
          backups.mydata = {
            path = "/tmp/data";
            pushServers.server = { };
          };
        };

        roles.admin.machines.admin.settings = {
          backupCleanupSchedule."*"."*" = {
            keep.last = 100;
            keep.hourly = "5d";
            keep.daily = "2w";
            keep.weekly = "6m";
            keep.monthly = "2y";
            keep.yearly = 1000;
            dryRun = true;
            prune = false;
          };

          backupCheckSchedule."*"."*" = {
            readData = "500M";
            timerConfig.OnCalendar = "hourly";
          };
        };
      };
    };
  };

  nodes = {
    server =
      { ... }:
      {
        services.openssh.enable = true;
        users.users.restic-push.password = "restic";
      };

    client =
      { ... }:
      {
        users.users.restic-client.password = "restic";
      };

    admin = { ... }: { };
  };

  # sshBackdoor.enable = true;
  # enableDebugHook = true;

  testScript =
    { ... }:
    ''
      import re

      start_all()

      machines = [server, client, admin]

      for m in machines:
          m.systemctl("start network-online.target")

      for m in machines:
          m.wait_for_unit("network-online.target")

      server.systemctl("start sshd.service")
      server.wait_for_unit("sshd.service")

      # Fetch the host key and place it in `known_hosts`
      # Note that the force command for restic-push@server will start an rclone server, and the resulting
      # output (raw HTTP2 handshake bytes) will confuse python when trying to parse them as UTF-8;
      # thus the pipe to /dev/null.

      client.succeed("${pkgs.coreutils}/bin/mkdir -p ~/.ssh")
      client.succeed("${pkgs.coreutils}/bin/touch ~/.ssh/known_hosts")
      client.succeed("ssh-keygen -t ed25519 -N "" -C "" -f ~/.ssh/id_ed25519")
      client.fail("ssh -oStrictHostKeyChecking=accept-new -oBatchMode=yes -oConnectTimeout=1 restic-push@server > /dev/null")
      # client.succeed("clan-restic-ssh-client -o StrictHostKeyChecking=accept-new restic-push@server hostname > /dev/null")

      admin.succeed("${pkgs.coreutils}/bin/mkdir -p ~/.ssh")
      admin.succeed("${pkgs.coreutils}/bin/touch ~/.ssh/known_hosts")
      admin.succeed("ssh-keygen -t ed25519 -N "" -C "" -f ~/.ssh/id_ed25519")
      admin.fail("ssh -oStrictHostKeyChecking=accept-new -oBatchMode=yes -oConnectTimeout=1 restic-push@server > /dev/null")
      # admin.succeed("clan-restic-ssh-admin -o StrictHostKeyChecking=accept-new restic-push@server hostname > /dev/null")


      # The client can create new backup snapshots:

      client.succeed("mkdir data")
      client.succeed("touch data/test-data.txt")
      client.succeed("head -c 8388608 /dev/random > data/test-data.txt")

      print("Backup 1:")
      output = client.succeed("clan-restic-push-backup server data")
      print(output)

      print("Backup 2:")
      output = client.succeed("clan-restic-push-backup server data --tag mydata")
      print(output)


      client.succeed("${pkgs.coreutils}/bin/mkdir -p /home/restic-client/.ssh")
      client.succeed("${pkgs.coreutils}/bin/cp -r ~/.ssh/known_hosts /home/restic-client/.ssh")
      client.succeed("${pkgs.coreutils}/bin/chown -R restic-client:restic /home/restic-client/.ssh")
      client.succeed("${pkgs.coreutils}/bin/chown -R restic-client:restic /var/lib/restic/client")


      print("Backup 3 (using systemd service):")
      startTimestamp = client.succeed("date +%s").strip()
      client.succeed("systemctl start --wait restic-push-backups")
      output = client.succeed(f"journalctl --since @{startTimestamp} -u restic-push-backups")
      print(output)

      print("Snapshots:")
      output = client.succeed("clan-restic-push-client server snapshots")
      print(output)

      print("Repo is append-only; deleting snapshots should fail:")
      # Restic still sometimes returns with exit code 0 in this case
      # see: https://github.com/restic/restic/issues/5233
      output = client.succeed("clan-restic-push-client server forget --keep-last 1 --prune --unsafe-allow-remove-all 2>&1 || true")
      print(output)
      assert re.search(r'unable to remove snapshot/[0-9a-z]+ from the repository', output), "deleting snapshots should fail"


      # Admin machines can manage repositories:

      print("Admin machines can access repo keys, too:")
      output = admin.succeed("clan-restic-repo-key client")
      print(output)

      print("Looking up non-client repo keys fails:")
      output = admin.fail("clan-restic-repo-key jabberwocky")
      print(output)

      print("Admin machines can access the repos, too:")
      output = admin.succeed("clan-restic-admin server client snapshots")
      print(output)

      print("Admin machines are able to delete snapshots:")
      admin.succeed("clan-restic-admin server client forget --keep-last 1 --prune --unsafe-allow-remove-all")
    '';
}
