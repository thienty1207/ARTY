import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/person_picture.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'person_harness.dart';

void main() {
  testWidgets('around the chosen one the picture is darkened, yet the others '
      'can still be made out', (tester) async {
    const boundary = Key('boundary');
    await pumpPersonScreen(
      tester,
      Scaffold(
        body: Center(
          child: SizedBox(
            width: 200,
            height: 200,
            child: RepaintBoundary(
              key: boundary,
              child: PersonPicture(
                frame: const ColoredBox(color: Color(0xFFFFFFFF)),
                aspectRatio: 1,
                maxHeight: 200,
                people: const [
                  FoundPerson(left: 0.1, top: 0.3, right: 0.4, bottom: 0.9),
                  FoundPerson(left: 0.6, top: 0.3, right: 0.9, bottom: 0.9),
                ],
                chosen: 0,
                chosenLabel: 'You',
                personName: (number) => 'Person $number',
                onChoose: (_) {},
                onTapNobody: () {},
              ),
            ),
          ),
        ),
      ),
    );

    final render = tester.renderObject<RenderRepaintBoundary>(
      find.byKey(boundary),
    );
    late ui.Image image;
    late ByteData pixels;
    await tester.runAsync(() async {
      image = await render.toImage();
      pixels = (await image.toByteData())!;
    });
    int red(int x, int y) => pixels.getUint8((y * image.width + x) * 4);

    // The middle of the chosen body, then the middle of the other one.
    expect(red(50, 120), 255);
    // Darker, but at least two thirds of the light is kept.
    expect(red(150, 120), inInclusiveRange(170, 230));
    image.dispose();
  });

  // A person's box spans the points of the body, and the highest of them is at the eyes: about
  // an eighth of the box above it has to be left for the head.
  testWidgets('the frame around a person leaves room for the head, and the '
      'label stays clear of it', (tester) async {
    final at = await _pixels(tester, const [
      FoundPerson(left: 0.1, top: 0.3, right: 0.4, bottom: 0.9),
    ]);

    // The box is at x 20 to 80 and y 60 to 180 of 200. Where the head is, nothing is darkened
    // and no line runs; so too just beside the box.
    expect(at(50, 45), _white);
    expect(at(16, 120), _white);
    final picture = tester.getRect(find.byKey(const Key('person-frame')));
    expect(tester.getRect(find.text('You')).bottom - picture.top, lessThan(45));
  });

  testWidgets('the frame of a person at the edge is drawn inside the picture', (
    tester,
  ) async {
    final at = await _pixels(tester, const [
      FoundPerson(left: 0.01, top: 0.01, right: 0.5, bottom: 0.99),
    ]);

    // The line runs along the top, the left and the bottom, not outside of them.
    expect(at(50, 3), isNot(_white));
    expect(at(3, 100), isNot(_white));
    expect(at(50, 196), isNot(_white));
  });
}

const _white = (255, 255, 255);

/// Draws a white picture of 200 by 200 with the first of [people] chosen, and returns the
/// colour of its pixels.
Future<(int, int, int) Function(int, int)> _pixels(
  WidgetTester tester,
  List<FoundPerson> people,
) async {
  const boundary = Key('boundary');
  await pumpPersonScreen(
    tester,
    Scaffold(
      body: Center(
        child: SizedBox(
          width: 200,
          height: 200,
          child: RepaintBoundary(
            key: boundary,
            child: PersonPicture(
              frame: const ColoredBox(color: Color(0xFFFFFFFF)),
              aspectRatio: 1,
              maxHeight: 200,
              people: people,
              chosen: 0,
              chosenLabel: 'You',
              personName: (number) => 'Person $number',
              onChoose: (_) {},
              onTapNobody: () {},
            ),
          ),
        ),
      ),
    ),
  );
  final render = tester.renderObject<RenderRepaintBoundary>(
    find.byKey(boundary),
  );
  late ui.Image image;
  late ByteData data;
  await tester.runAsync(() async {
    image = await render.toImage();
    data = (await image.toByteData())!;
  });
  final width = image.width;
  image.dispose();
  return (x, y) {
    final i = (y * width + x) * 4;
    return (data.getUint8(i), data.getUint8(i + 1), data.getUint8(i + 2));
  };
}
