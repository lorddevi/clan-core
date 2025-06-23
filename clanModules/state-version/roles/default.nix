{ ... }:
{
  assertions = [
    {
      assertion = true;
      message = ''
        The state-version module is deprecated and has been migrated to a clan option.
        Migrate your configuration to use it directly by setting:

        `clan.core.settings.state-version = true`
      '';
    }
  ];
}
