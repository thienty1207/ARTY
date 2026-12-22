import 'dart:io';

import 'package:arty/features/video_input/data/arty_clip_files.dart';
import 'package:arty/features/video_input/data/blob_url_owner.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:flutter_test/flutter_test.dart';

/// Real files in a real temporary folder (synthetic bytes only). Nothing here touches the user's
/// own files: every path is created below a fresh folder that the test deletes.
void main() {
  late Directory base;
  late Directory cache; // the folder ARTY owns
  late Directory thumbs; // ARTY's thumbnail folder, inside the cache
  late Directory outside; // a neighbour that must never be touched
  late ArtyClipFiles files;
  var now = DateTime(2026, 12, 18, 12);

  setUp(() {
    base = Directory.systemTemp.createTempSync('arty_files_test');
    cache = Directory('${base.path}/cache')..createSync();
    thumbs = Directory('${cache.path}/arty_video_input')..createSync();
    outside = Directory('${base.path}/outside')..createSync();
    now = DateTime(2026, 12, 18, 12);
    files = ArtyClipFiles(
      ownedRoots: () async => [cache.path],
      thumbnailDirectory: () async => thumbs.path,
      clock: () => now,
    );
  });
  tearDown(() => base.deleteSync(recursive: true));

  File make(String path, {int bytes = 16}) => File(path)
    ..createSync(recursive: true)
    ..writeAsBytesSync(List.filled(bytes, 7));

  LocalMediaRef ref(String path, {bool owned = true}) =>
      LocalMediaRef(path: path, ownedByArty: owned, sizeBytes: 16);

  VideoClip clipWith({LocalMediaRef? media, ThumbnailRef? thumbnail}) {
    const meta = VideoMetadata(
      sizeBytes: 16,
      durationMs: 12000,
      hasVideoTrack: true,
      decodeSupport: DecodeSupport.supported,
      source: MetadataSource.synthetic,
    );
    return VideoClip(
      id: 'c1',
      role: VideoRole.personal,
      metadata: meta,
      validation: validateVideo(meta, VideoInputLimits.defaults),
      media: media,
      thumbnail: thumbnail,
    );
  }

  group('what ARTY deletes', () {
    test('its own copy of a video, and nothing next to it', () async {
      final mine = make(
        '${cache.path}/aaaaaaaa-1111-4111-8111-000000000001/a.mp4',
      );
      final neighbour = make(
        '${cache.path}/aaaaaaaa-1111-4111-8111-000000000001/b.mp4',
      );
      final other = make('${cache.path}/keep.txt');
      await files.releaseMedia(ref(mine.path));
      expect(mine.existsSync(), isFalse);
      expect(neighbour.existsSync(), isTrue, reason: 'a sibling file');
      expect(other.existsSync(), isTrue, reason: 'a file in the shared cache');
      expect(
        Directory('${cache.path}/aaaaaaaa-1111-4111-8111-000000000001')
            .existsSync(),
        isTrue,
        reason: 'the folder stays',
      );
    });

    test('never a file the user owns, whatever its location', () async {
      final theirs = make(
        '${cache.path}/aaaaaaaa-1111-4111-8111-000000000001/c.mp4',
      );
      await files.releaseMedia(ref(theirs.path, owned: false));
      expect(theirs.existsSync(), isTrue);
    });

    test(
      'never a file outside the folders ARTY owns, even if flagged as ARTY\'s',
      () async {
        final foreign = make('${outside.path}/important.mp4');
        await files.releaseMedia(ref(foreign.path));
        expect(foreign.existsSync(), isTrue);
      },
    );

    test('never through a ".." that climbs out of the owned folder', () async {
      final foreign = make('${outside.path}/important.mp4');
      await files.releaseMedia(
        ref(
          '${cache.path}/aaaaaaaa-1111-4111-8111-000000000001/../../outside/important.mp4',
        ),
      );
      expect(foreign.existsSync(), isTrue);
    });

    test('never a folder, and never recursively', () async {
      final inner = make('${cache.path}/folder/inner.mp4');
      await files.releaseMedia(ref('${cache.path}/folder'));
      expect(inner.existsSync(), isTrue);
    });

    test('a file that is already gone is not an error', () async {
      await files.releaseMedia(
        ref(
          '${cache.path}/aaaaaaaa-1111-4111-8111-000000000001/never-existed.mp4',
        ),
      );
    });

    test(
      'a thumbnail is deleted only by its own name and from its own folder',
      () async {
        final good = make('${thumbs.path}/thumb_c1.jpg');
        final wrongName = make('${thumbs.path}/holiday.jpg');
        final elsewhere = make('${cache.path}/thumb_c1.jpg');
        for (final f in [good, wrongName, elsewhere]) {
          await files.release(
            clipWith(
              thumbnail: ThumbnailRef(filePath: f.path, width: 1, height: 1),
            ),
          );
        }
        expect(good.existsSync(), isFalse);
        expect(
          wrongName.existsSync(),
          isTrue,
          reason: 'not a name ARTY writes',
        );
        expect(
          elsewhere.existsSync(),
          isTrue,
          reason: 'not ARTY\'s thumbnail folder',
        );
      },
    );

    test('release deletes both the thumbnail and the copy of a clip', () async {
      final t = make('${thumbs.path}/thumb_c1.jpg');
      final m = make(
        '${cache.path}/aaaaaaaa-1111-4111-8111-000000000001/a.mp4',
      );
      await files.release(
        clipWith(
          media: ref(m.path),
          thumbnail: ThumbnailRef(filePath: t.path, width: 1, height: 1),
        ),
      );
      expect(t.existsSync(), isFalse);
      expect(m.existsSync(), isFalse);
    });
  });

  group('what counts as a copy made by the picker', () {
    const u = 'aaaaaaaa-1111-4111-8111-000000000002';

    test('an Android copy (<cache>/<uuid>/<name>) goes, and its empty folder with it', () async {
      final m = make('${cache.path}/$u/clip.mp4');
      await files.releaseMedia(ref(m.path));
      expect(m.existsSync(), isFalse);
      expect(Directory('${cache.path}/$u').existsSync(), isFalse);
    });

    test('the folder stays while anything else is in it', () async {
      final m = make('${cache.path}/$u/clip.mp4');
      final other = make('${cache.path}/$u/other.bin');
      await files.releaseMedia(ref(m.path));
      expect(m.existsSync(), isFalse);
      expect(other.existsSync(), isTrue);
      expect(Directory('${cache.path}/$u').existsSync(), isTrue);
    });

    test('an iOS copy (<tmp>/image_picker_<guid><name>) goes', () async {
      final m = make('${cache.path}/image_picker_9F2A-clip.mov');
      await files.releaseMedia(ref(m.path));
      expect(m.existsSync(), isFalse);
    });

    test(
      'a file in the owned folder that is not shaped like a picker copy stays',
      () async {
        final loose = make('${cache.path}/something-else.mp4');
        final plain = make('${cache.path}/not-a-uuid/clip.mp4');
        await files.releaseMedia(ref(loose.path));
        await files.releaseMedia(ref(plain.path));
        expect(loose.existsSync(), isTrue);
        expect(plain.existsSync(), isTrue);
      },
    );
  });

  group('links', () {
    /// A directory link: a junction on Windows (needs no privilege), a symlink elsewhere.
    bool linkDir(String link, String target) {
      try {
        if (Platform.isWindows) {
          final r = Process.runSync('cmd', [
            '/c',
            'mklink',
            '/J',
            link.replaceAll('/', r'\'),
            target.replaceAll('/', r'\'),
          ]);
          return r.exitCode == 0;
        }
        Link(link).createSync(target);
        return true;
      } on Object {
        return false;
      }
    }

    test(
      'a file reached through a link that leaves the owned folder survives',
      () async {
        final foreign = make('${outside.path}/important.mp4');
        if (!linkDir('${cache.path}/escape', outside.path)) {
          markTestSkipped('this machine cannot create directory links');
          return;
        }
        await files.releaseMedia(ref('${cache.path}/escape/important.mp4'));
        expect(foreign.existsSync(), isTrue);
      },
    );

    test('a symbolic link to a file is never followed or deleted', () async {
      final foreign = make('${outside.path}/important.mp4');
      final link =
          '${cache.path}/aaaaaaaa-1111-4111-8111-000000000001/link.mp4';
      Directory('${cache.path}/aaaaaaaa-1111-4111-8111-000000000001')
          .createSync();
      try {
        Link(link).createSync(foreign.path);
      } on Object {
        markTestSkipped('this machine cannot create file symlinks');
        return;
      }
      await files.releaseMedia(ref(link));
      expect(foreign.existsSync(), isTrue);
      expect(
        FileSystemEntity.typeSync(link, followLinks: false),
        FileSystemEntityType.link,
      );
    });
  });

  group('leftovers of an earlier run', () {
    test('old thumbnails by ARTY\'s own name go, recent ones and everything else stay', () async {
      final old = make('${thumbs.path}/thumb_old-1.jpg');
      old.setLastModifiedSync(now.subtract(const Duration(hours: 3)));
      final fresh = make('${thumbs.path}/thumb_fresh.jpg');
      fresh.setLastModifiedSync(now.subtract(const Duration(minutes: 1)));
      final notOurs = make('${thumbs.path}/notes.txt');
      notOurs.setLastModifiedSync(now.subtract(const Duration(days: 9)));
      final almost = make('${thumbs.path}/thumb_x.jpg.bak');
      almost.setLastModifiedSync(now.subtract(const Duration(days: 9)));
      final elsewhere = make('${cache.path}/thumb_old-2.jpg');
      elsewhere.setLastModifiedSync(now.subtract(const Duration(days: 9)));
      final inSub = make('${thumbs.path}/sub/thumb_old-3.jpg');
      inSub.setLastModifiedSync(now.subtract(const Duration(days: 9)));

      await files.sweepStale();

      expect(old.existsSync(), isFalse);
      expect(
        fresh.existsSync(),
        isTrue,
        reason: 'could belong to a live session',
      );
      expect(notOurs.existsSync(), isTrue);
      expect(almost.existsSync(), isTrue);
      expect(
        elsewhere.existsSync(),
        isTrue,
        reason: 'outside the thumbnail folder',
      );
      expect(inSub.existsSync(), isTrue, reason: 'never recursive');
    });

    test(
      'a thumbnail folder outside the owned folders is left alone',
      () async {
        final stray = make('${outside.path}/thumb_old.jpg');
        stray.setLastModifiedSync(now.subtract(const Duration(days: 9)));
        final bad = ArtyClipFiles(
          ownedRoots: () async => [cache.path],
          thumbnailDirectory: () async => outside.path,
          clock: () => now,
        );
        await bad.sweepStale();
        expect(stray.existsSync(), isTrue);
      },
    );

    test('a missing thumbnail folder is not an error', () async {
      thumbs.deleteSync();
      await files.sweepStale();
    });
  });

  group('web object URLs', () {
    late List<String> revoked;
    late BlobUrlOwner owner;
    setUp(() {
      revoked = [];
      owner = BlobUrlOwner(revoke: revoked.add);
    });

    test('the clip\'s hold alone frees the URL when it is released', () {
      owner.adopt('blob:http://x/1');
      expect(owner.live, 1);
      owner.release('blob:http://x/1');
      expect(revoked, ['blob:http://x/1']);
      expect(owner.live, 0);
      expect((owner.adopted, owner.revoked), (1, 1));
    });

    test('an open player keeps the URL alive until it closes', () {
      owner.adopt('blob:http://x/1');
      owner.retain('blob:http://x/1'); // preview opens
      owner.release(
        'blob:http://x/1',
      ); // the clip is removed while the preview is open
      expect(revoked, isEmpty);
      owner.release('blob:http://x/1'); // preview closes
      expect(revoked, ['blob:http://x/1']);
    });

    test('a URL ARTY never adopted is never revoked', () {
      owner.retain('blob:http://other/9');
      owner.release('blob:http://other/9');
      owner.release('https://example.com/video.mp4');
      expect(revoked, isEmpty);
    });

    test('only blob URLs can be adopted', () {
      owner.adopt('https://example.com/video.mp4');
      expect(owner.live, 0);
    });

    test('a second release does not revoke twice', () {
      owner.adopt('blob:http://x/1');
      owner.release('blob:http://x/1');
      owner.release('blob:http://x/1');
      expect(revoked, hasLength(1));
    });

    test('twenty replacements leave no URL alive', () {
      for (var i = 0; i < 20; i++) {
        owner.adopt('blob:http://x/$i');
        if (i > 0) owner.release('blob:http://x/${i - 1}');
      }
      owner.release('blob:http://x/19');
      expect((owner.adopted, owner.revoked, owner.live), (20, 20, 0));
    });
  });
}
