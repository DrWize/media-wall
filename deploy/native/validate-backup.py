"""Validate the exact paths and link destinations produced by backup.sh."""
import posixpath
import sys
import tarfile


TREES = ('etc/media-wall', 'var/lib/media-wall', 'opt/media-wall/releases',
         'opt/media-wall/python', 'opt/media-wall/tools',
         'etc/systemd/system/media-wall.service.d')
FILES = ('opt/media-wall/current', 'opt/media-wall/previous-release',
         'etc/systemd/system/media-wall.service',
         'etc/systemd/system/media-wall-update-review.service',
         'etc/systemd/system/media-wall-update-review.timer',
         'etc/apt/apt.conf.d/52media-wall-security',
         'etc/systemd/journald.conf.d/media-wall.conf')


def allowed(name):
    return name in FILES or any(name == tree or name.startswith(tree + '/') for tree in TREES)


def validate(archive):
    with tarfile.open(archive, 'r:gz') as backup:
        members = backup.getmembers()
        names = set()
        for member in members:
            name = member.name.rstrip('/')
            if (name.startswith('/') or '..' in name.split('/') or
                    posixpath.normpath(name) != name or not allowed(name) or
                    name in names or not (member.isfile() or member.isdir() or
                                          member.issym() or member.islnk())):
                raise ValueError('Unexpected backup path or file type')
            names.add(name)
            if member.issym() or member.islnk():
                link = member.linkname
                target = (link.lstrip('/') if link.startswith('/') else
                          posixpath.normpath(posixpath.join(posixpath.dirname(name), link))
                          if member.issym() else posixpath.normpath(link))
                if not allowed(target):
                    raise ValueError('Unexpected backup link destination')
        # Never extract children through an archive-controlled link.
        links = {m.name.rstrip('/') for m in members if m.issym() or m.islnk()}
        if any(any(name.startswith(link + '/') for link in links) for name in names):
            raise ValueError('Backup entry traverses a link')
        if not {'etc/media-wall', 'var/lib/media-wall', 'opt/media-wall/current'} <= names:
            raise ValueError('Incomplete Media Wall backup')


if __name__ == '__main__':
    try:
        validate(sys.argv[1])
    except (ValueError, tarfile.TarError, OSError):
        sys.exit('Invalid Media Wall backup')
