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
}
