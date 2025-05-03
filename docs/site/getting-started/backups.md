# Introduction to Backups

When you're managing your own services, creating regular backups is crucial to
ensure your data's safety. This guide introduces you to Clan's built-in backup
functionalities.

Clan supports backing up your data to both local storage devices (like USB
drives) and remote servers, using well-known tools.

Currently the following backup tools are supported as backend for clan's backup
functionalities:

- borgbackup
- restic
- rsnapshot (localbackup)

We might add more options in the future, but for now, let's dive into how you
can secure your data.

Services managed with clan modules expose their respective state directories to
all configured backup backends. When backing up, data in these directories will
automatically be included in the snapshot.

It is possible to speciy additional folders, which you want to include in your
backup. These can be added to a `clan.core.state` entry and will get picked up
by the backup job. For example, to backup your home and root directories add:

```nix
{ clan.core.state.userdata.folders = [ "/home" "/root" ]; }
```

## Backup Management

After configuring one of the backends, you will be able to use `clan backups create`,
`clan backups list`, and `clan backups restore` to create, list and restore
backups using a uniform interface


### Listing Backups

To see available backups for a machine, run:

```bash
clan backups list mymachine
```

### Manual backups

In addition to scheduled backups, you can create a backup manually by running:

```bash
clan backups create mymachine
```

### Restoring Backups

To restore a backup, use one of the backup names shown by `clan backups list` and run:

```bash
clan backups list mymachine
clan backups restore mymachine <backend> <backup name>
```

# Backup Backends

## Localbackup

Localbackup lets you backup your data onto physical storage devices connected to your computer,
such as USB hard drives or network-attached storage. It uses a tool called rsnapshot for this purpose.

### Setting Up Localbackup

1. **Identify Your Backup Device:**

First, figure out which device you'll use for backups. You can see all connected devices by running this command in your terminal:

```bash
lsblk --output NAME,PTUUID,FSTYPE,SIZE,MOUNTPOINT
```

Look for the device you intend to use for backups and note its details.

2. **Configure Your Backup Device:**

Once you've identified your device, you'll need to add it to your configuration.
Here's an example NixOS configuration for a device located at `/dev/sda2` with an `ext4` filesystem:

```nix
{
  fileSystems."/mnt/hdd" = {
    device = "/dev/sda2";
    fsType = "ext4";
    options = [ "defaults" "noauto" ];
  };
}
```

Replace `/dev/sda2` with your device and `/mnt/hdd` with your preferred mount point.

3. **Set Backup Targets:** Next, define where on your device you'd like the backups to be stored:

```nix
{
 clan.localbackup.targets.hdd = {
   directory = "/mnt/hdd/backup";
   mountpoint = "/mnt/hdd";
 };
}
```

Change `/mnt/hdd` to the actual mount point you're using.

## Borgbackup

Borgbackup splits the backup process into two parts: a backup client that sends
data to a backup server. The server stores the backups.

### Setting Up the Borgbackup Client

1. **Specify Backup Server:**

Start by indicating where your backup data should be sent. Replace `hostname` with your server's address:

```nix
{
  clan.borgbackup.destinations = {
    myhostname = {
      repo = "borg@backuphost:/var/lib/borgbackup/myhostname";
    };
  };
}
```

2. **Generate Backup Credentials:**

Run `clan vars generate <yourmachine>` to prepare your machine for backup,
creating necessary SSH keys and credentials.

### Setting Up the Borgbackup Server

1. **Configure Backup Repository:**

On the server where backups will be stored, enable the SSH daemon and set up a repository for each client:

```nix
{
  services.borgbackup.repos.myhostname = {
    path = "/var/lib/borgbackup/myhostname";
    authorizedKeys = [
      (builtins.readFile  (config.clan.core.settings.directory + "/machines/myhostname/vars/borgbackup.ssh.pub"))
    ];
  };
}
```

Ensure the path to the public key is correct.

2. **Update Your Systems:** Apply your changes by running `clan machines update` to both the server and your client

Backups are scheduled to be automatically performed nightly. To check the next scheduled backup, use:

```bash
systemctl list-timers | grep -E 'NEXT|borg'
```

## Restic

The restic backend supports backing up to a different host within your clan or
to an external target. External targets can also be S3 object storage
destinations, in which case you will be prompted for credentials

### Configuration

Restic is configured via the
[inventory](https://docs.clan.lol/reference/nix-api/inventory). It provides two
roles `client` and `server`. 

The following example shows possible configuration options. It will create jobs
to back up two machines (`myclient` and `myclient2`) to two targets
rendundandly: An external S3 target (`backblaze-s3`) and a local target
(`local-nas`) which is located on the machine `myserver`.

```nix

inventory.services = {
  restic.clan-backup = {
    roles.server.machines = [ "myserver1" ];
    roles.server.config.directory = "/var/lib/restic";

    roles.client.machines = [
      "myclient1"
      "myclient2"
    ];

    roles.client.config = {
      destinations = {

        # Local target
        local-nas.target = "myserver";
        local-nas.target-ip = "192.168.7.2";

        # External target
        backblaze-s3.externalTarget.connectionString = "s3:https://xxx.backblazeb2.com/my-bucket";
      };
    };
  };
};
```

#### rclone backend configuration

You can use the rclone settings to tell restic to automatically start an rclone server that then
can be used to transmit the data.

```nix
inventory.services = {
  restic.clan-backup = {
    roles.server.machines = [ "myserver1" ];
    roles.server.config.directory = "/var/lib/restic";

    roles.client.machines = [
      "myclient1"
      "myclient2"
    ];

    roles.client.config = {
      destinations = {

        # Local target
        local-nas.target = "myserver";
        local-nas.target-ip = "192.168.7.2";

        # External target for hetzner storage box
        hetzner-storage-box.externalTarget.connectionString = "rclone:u415891.your-storagebox.de";
        hetzner-storage-box.externalTarget.rclone = {
          host = "u415891.your-storagebox.de";
          user = "u415891";
          port = "23";
        };
      };
    };
  };
};
```
