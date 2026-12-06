from django.core.management import call_command
from django.test.runner import DiscoverRunner


class ThrottleCacheTestRunner(DiscoverRunner):
    """Create the cache table in the test database.

    Authentication throttling uses Django's database cache, whose table is
    created by the documented release step rather than by a migration. Tests
    need the same table, so the runner mirrors `createcachetable` after the
    test databases are created.
    """

    def setup_databases(self, **kwargs):
        old_config = super().setup_databases(**kwargs)
        call_command('createcachetable', verbosity=0)
        return old_config
