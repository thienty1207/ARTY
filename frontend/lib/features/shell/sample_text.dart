/// A piece of synthetic preview text in both languages. Only debug sample data uses it: real
/// data will arrive already in the user's language, and it never goes in the ARB files, so a
/// release build holds none of it.
class SampleText {
  const SampleText(this.en, this.vi);
  final String en;
  final String vi;

  String of(String languageCode) => languageCode == 'vi' ? vi : en;
}
