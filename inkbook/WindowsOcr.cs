// Stock Windows OCR. One process and one language engine can read many textbook pages.
using System;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using System.Threading;
using Windows.Foundation;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Storage;

class WindowsOcr {
    static T Complete<T>(IAsyncOperation<T> operation) {
        while (operation.Status == AsyncStatus.Started) Thread.Sleep(5);
        try { return operation.GetResults(); }
        finally { operation.Close(); }
    }
    static void Main() {
        Console.InputEncoding = new UTF8Encoding(false);
        Console.OutputEncoding = new UTF8Encoding(false);
        var json = new JavaScriptSerializer();
        var languages = OcrEngine.AvailableRecognizerLanguages;
        var language = languages.FirstOrDefault(l => l.LanguageTag.StartsWith("zh")) ?? languages.FirstOrDefault();
        if (language == null) return;
        var engine = OcrEngine.TryCreateFromLanguage(language);
        if (engine == null) return;
        Console.WriteLine(json.Serialize(new { language = language.LanguageTag }));
        string path;
        while ((path = Console.ReadLine()) != null) {
            try {
                var file = Complete(StorageFile.GetFileFromPathAsync(path));
                using (var stream = Complete(file.OpenAsync(FileAccessMode.Read))) {
                    var decoder = Complete(BitmapDecoder.CreateAsync(stream));
                    using (var image = Complete(decoder.GetSoftwareBitmapAsync())) {
                        var result = Complete(engine.RecognizeAsync(image));
                        var lines = result.Lines.Select(l => new { t = l.Text,
                            x = l.Words[0].BoundingRect.X / image.PixelWidth,
                            y = l.Words[0].BoundingRect.Y / image.PixelHeight });
                        Console.WriteLine(json.Serialize(new { lines = lines.ToArray() }));
                    }
                }
            } catch (Exception error) {
                Console.WriteLine(json.Serialize(new { error = error.GetBaseException().Message }));
            }
        }
    }
}
