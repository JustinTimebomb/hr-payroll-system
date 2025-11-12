using System;
using System.Linq;
using DPUruNet;
using Newtonsoft.Json;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Threading;

namespace SimpleFingerprintCapture
{
    class Program
    {
        private static Reader currentReader = null;
        private static Fmd capturedTemplate = null;
        private static Bitmap capturedImage = null;
        private static bool captureComplete = false;
        private static readonly object captureLock = new object();

        static void Main(string[] args)
        {
            try
            {
                // Check command line arguments
                if (args.Length == 0)
                {
                    OutputError("No command specified. Usage: SimpleFingerprintCapture.exe [check|capture|verify]");
                    return;
                }

                string command = args[0].ToLower();

                switch (command)
                {
                    case "check":
                        CheckReader();
                        break;
                    case "capture":
                        CaptureFingerprint();
                        break;
                    case "verify":
                        if (args.Length < 2)
                        {
                            OutputError("Verify command requires template file path");
                            return;
                        }
                        VerifyFingerprint(args[1]);
                        break;
                    case "info":
                        GetReaderInfo();
                        break;
                    default:
                        OutputError($"Unknown command: {command}");
                        break;
                }
            }
            catch (Exception ex)
            {
                OutputError($"Fatal error: {ex.Message}");
            }
        }

        // ============================================================================
        // CHECK READER COMMAND
        // ============================================================================
        static void CheckReader()
        {
            try
            {
                ReaderCollection readers = ReaderCollection.GetReaders();

                if (readers == null || readers.Count == 0)
                {
                    OutputError("No fingerprint readers found. Please check USB connection and drivers.");
                    return;
                }

                // Try to open first reader
                Reader reader = readers[0];
                Constants.ResultCode result = reader.Open(Constants.CapturePriority.DP_PRIORITY_COOPERATIVE);

                if (result != Constants.ResultCode.DP_SUCCESS)
                {
                    OutputError($"Could not open reader. Error code: {result}");
                    return;
                }

                // Get capabilities
                Reader.Capabilities caps = reader.GetCapabilities();

                reader.Close();

                OutputSuccess(new
                {
                    device_name = reader.Description.Name,
                    serial_number = reader.Description.SerialNumber ?? "Unknown",
                    message = "Reader connected and operational"
                });
            }
            catch (Exception ex)
            {
                OutputError($"Error checking reader: {ex.Message}");
            }
        }

        // ============================================================================
        // CAPTURE FINGERPRINT COMMAND
        // ============================================================================
        static void CaptureFingerprint()
        {
            try
            {
                // Initialize reader
                if (!InitializeReader())
                {
                    OutputError("Failed to initialize fingerprint reader");
                    return;
                }

                // Start capture
                Constants.ResultCode result = currentReader.CaptureImage(
                    Constants.Formats.Fid.ANSI,
                    Constants.CaptureProcessing.DP_IMG_PROC_DEFAULT,
                    currentReader.GetCapabilities().Resolutions[0]
                );

                if (result != Constants.ResultCode.DP_SUCCESS)
                {
                    CloseReader();
                    OutputError($"Failed to start capture. Error: {result}");
                    return;
                }

                // Wait for capture with timeout (30 seconds)
                captureComplete = false;
                currentReader.On_Captured += OnCaptured;

                int timeout = 30000; // 30 seconds
                int elapsed = 0;
                int checkInterval = 100; // Check every 100ms

                while (!captureComplete && elapsed < timeout)
                {
                    Thread.Sleep(checkInterval);
                    elapsed += checkInterval;
                }

                currentReader.On_Captured -= OnCaptured;

                if (!captureComplete)
                {
                    CloseReader();
                    OutputError("Timeout: No fingerprint detected within 30 seconds");
                    return;
                }

                // Check if we got data
                if (capturedTemplate == null || capturedImage == null)
                {
                    CloseReader();
                    OutputError("Capture completed but no data received");
                    return;
                }

                // Convert image to Base64 PNG
                string imageBase64;
                using (MemoryStream ms = new MemoryStream())
                {
                    capturedImage.Save(ms, ImageFormat.Png);
                    imageBase64 = Convert.ToBase64String(ms.ToArray());
                }

                // Convert template to Base64
                string templateBase64 = Convert.ToBase64String(capturedTemplate.Data);

                // Calculate quality score (0-100)
                int quality = CalculateQualityScore(capturedImage);

                CloseReader();

                OutputSuccess(new
                {
                    image = imageBase64,
                    template = templateBase64,
                    quality = quality,
                    message = "Fingerprint captured successfully"
                });
            }
            catch (Exception ex)
            {
                CloseReader();
                OutputError($"Capture error: {ex.Message}");
            }
        }

        // ============================================================================
        // VERIFY FINGERPRINT COMMAND
        // ============================================================================
        static void VerifyFingerprint(string templateFilePath)
        {
            try
            {
                // Load stored template
                if (!File.Exists(templateFilePath))
                {
                    OutputError($"Template file not found: {templateFilePath}");
                    return;
                }

                string storedTemplateBase64 = File.ReadAllText(templateFilePath).Trim();
                byte[] storedTemplateData = Convert.FromBase64String(storedTemplateBase64);
                Fmd storedTemplate = Fmd.DeserializeFmd(storedTemplateData);

                // Capture new fingerprint
                if (!InitializeReader())
                {
                    OutputError("Failed to initialize fingerprint reader");
                    return;
                }

                Constants.ResultCode result = currentReader.CaptureImage(
                    Constants.Formats.Fid.ANSI,
                    Constants.CaptureProcessing.DP_IMG_PROC_DEFAULT,
                    currentReader.GetCapabilities().Resolutions[0]
                );

                if (result != Constants.ResultCode.DP_SUCCESS)
                {
                    CloseReader();
                    OutputError($"Failed to start capture for verification. Error: {result}");
                    return;
                }

                // Wait for capture
                captureComplete = false;
                currentReader.On_Captured += OnCaptured;

                int timeout = 30000;
                int elapsed = 0;
                int checkInterval = 100;

                while (!captureComplete && elapsed < timeout)
                {
                    Thread.Sleep(checkInterval);
                    elapsed += checkInterval;
                }

                currentReader.On_Captured -= OnCaptured;

                if (!captureComplete || capturedTemplate == null)
                {
                    CloseReader();
                    OutputError("Failed to capture fingerprint for verification");
                    return;
                }

                // Compare templates
                int falseMatchRate = (int)Constants.FalseMatchRate.BIOSECURE_FMR_NORMAL;
                Comparison.Result compResult = Comparison.Compare(capturedTemplate, 0, storedTemplate, 0, falseMatchRate);

                bool matched = (compResult == Comparison.Result.MATCH);
                // Confidence is inverse of dissimilarity (rough estimate)
                double confidence = matched ? 0.85 : 0.20; // Simplified confidence scoring

                CloseReader();

                OutputSuccess(new
                {
                    matched = matched,
                    confidence = confidence,
                    message = matched ? "Fingerprint verified successfully" : "Fingerprint does not match"
                });
            }
            catch (Exception ex)
            {
                CloseReader();
                OutputError($"Verification error: {ex.Message}");
            }
        }

        // ============================================================================
        // GET READER INFO COMMAND
        // ============================================================================
        static void GetReaderInfo()
        {
            try
            {
                ReaderCollection readers = ReaderCollection.GetReaders();

                if (readers == null || readers.Count == 0)
                {
                    OutputError("No fingerprint readers found");
                    return;
                }

                Reader reader = readers[0];

                OutputSuccess(new
                {
                    device_name = reader.Description.Name,
                    serial_number = reader.Description.SerialNumber ?? "Unknown",
                    sdk_version = "DigitalPersona U.are.U SDK",
                    status = "Connected"
                });
            }
            catch (Exception ex)
            {
                OutputError($"Error getting reader info: {ex.Message}");
            }
        }

        // ============================================================================
        // HELPER METHODS
        // ============================================================================

        static bool InitializeReader()
        {
            try
            {
                ReaderCollection readers = ReaderCollection.GetReaders();

                if (readers == null || readers.Count == 0)
                {
                    return false;
                }

                currentReader = readers[0];
                Constants.ResultCode result = currentReader.Open(Constants.CapturePriority.DP_PRIORITY_COOPERATIVE);

                return (result == Constants.ResultCode.DP_SUCCESS);
            }
            catch
            {
                return false;
            }
        }

        static void CloseReader()
        {
            try
            {
                if (currentReader != null)
                {
                    currentReader.Close();
                    currentReader = null;
                }
            }
            catch { }
        }

        static void OnCaptured(CaptureResult captureResult)
        {
            lock (captureLock)
            {
                try
                {
                    if (captureResult.ResultCode != Constants.ResultCode.DP_SUCCESS)
                    {
                        captureComplete = true;
                        return;
                    }

                    if (captureResult.Data == null)
                    {
                        captureComplete = true;
                        return;
                    }

                    // Convert captured data to FID format
                    Fid fid = Fid.Parse(captureResult.Data.Data);

                    if (fid == null)
                    {
                        captureComplete = true;
                        return;
                    }

                    // Create enrollment template
                    Fmd fmd = null;
                    Constants.ResultCode result = Fmd.Create(
                        fid.Data,
                        (int)Constants.Formats.Fmd.ANSI,
                        Constants.Formats.Fmd.ANSI,
                        currentReader.GetCapabilities().Resolutions[0],
                        out fmd
                    );

                    if (result != Constants.ResultCode.DP_SUCCESS || fmd == null)
                    {
                        captureComplete = true;
                        return;
                    }

                    capturedTemplate = fmd;

                    // Convert to bitmap image
                    foreach (Fid.Fiv fiv in fid.Views)
                    {
                        capturedImage = ConvertSampleToBitmap(fiv.RawImage, fiv.Width, fiv.Height);
                        break; // Use first view
                    }

                    captureComplete = true;
                }
                catch
                {
                    captureComplete = true;
                }
            }
        }

        static Bitmap ConvertSampleToBitmap(byte[] sample, int width, int height)
        {
            Bitmap bmp = new Bitmap(width, height, System.Drawing.Imaging.PixelFormat.Format8bppIndexed);

            // Set grayscale palette
            ColorPalette palette = bmp.Palette;
            for (int i = 0; i < 256; i++)
            {
                palette.Entries[i] = Color.FromArgb(i, i, i);
            }
            bmp.Palette = palette;

            // Copy sample data to bitmap
            Rectangle rect = new Rectangle(0, 0, width, height);
            BitmapData bmpData = bmp.LockBits(rect, ImageLockMode.WriteOnly, bmp.PixelFormat);

            try
            {
                IntPtr ptr = bmpData.Scan0;
                System.Runtime.InteropServices.Marshal.Copy(sample, 0, ptr, sample.Length);
            }
            finally
            {
                bmp.UnlockBits(bmpData);
            }

            return bmp;
        }

        static int CalculateQualityScore(Bitmap image)
        {
            // Simple quality estimation based on contrast
            // Real implementation would use NFIQ (NIST Fingerprint Image Quality)
            try
            {
                long totalPixels = 0;
                long darkPixels = 0;

                for (int y = 0; y < Math.Min(image.Height, 100); y += 10)
                {
                    for (int x = 0; x < Math.Min(image.Width, 100); x += 10)
                    {
                        Color pixel = image.GetPixel(x, y);
                        int brightness = (pixel.R + pixel.G + pixel.B) / 3;

                        totalPixels++;
                        if (brightness < 180) darkPixels++;
                    }
                }

                // Good fingerprint should have reasonable dark/light ratio
                double ratio = (double)darkPixels / totalPixels;
                int quality = (int)(ratio * 150); // Scale to 0-100 range

                // Clamp between 0 and 100
                return Math.Max(0, Math.Min(100, quality));
            }
            catch
            {
                return 50; // Default medium quality
            }
        }

        // ============================================================================
        // OUTPUT METHODS
        // ============================================================================

        static void OutputSuccess(object data)
        {
            var output = new
            {
                success = true,
                data
            };

            // Flatten data properties to root level
            var json = JsonConvert.SerializeObject(data);
            var flatOutput = "{\n  \"success\": true,\n" + json.Substring(1);

            Console.WriteLine(flatOutput);
        }

        static void OutputError(string errorMessage)
        {
            var output = new
            {
                success = false,
                error = errorMessage
            };

            Console.WriteLine(JsonConvert.SerializeObject(output, Formatting.Indented));
        }
    }
}
