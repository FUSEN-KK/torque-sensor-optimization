using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

public static class SolidWorksDimensionCopy
{
    private const double MetersPerMillimeter = 0.001;
    private const int SilentSave = (int)swSaveAsOptions_e.swSaveAsOptions_Silent;

    private static bool SamePath(IModelDoc2 part, string expected)
    {
        return part != null
            && String.Equals(part.GetPathName(), expected, StringComparison.OrdinalIgnoreCase);
    }

    private static IModelDoc2 OpenCopy(
        ISldWorks app, string path, string configuration, bool readOnly, out int warnings)
    {
        int errors = 0;
        warnings = 0;
        int options = (int)swOpenDocOptions_e.swOpenDocOptions_Silent;
        if (readOnly)
            options |= (int)swOpenDocOptions_e.swOpenDocOptions_ReadOnly;

        var part = app.OpenDoc6(path, (int)swDocumentTypes_e.swDocPART, options,
            configuration, ref errors, ref warnings) as IModelDoc2;
        if (!SamePath(part, path))
            throw new InvalidOperationException("Open did not return the expected copy. Code " + errors);
        return part;
    }

    private static void CheckConfiguration(IModelDoc2 part, string configuration)
    {
        if (!String.Equals(part.ConfigurationManager.ActiveConfiguration.Name, configuration,
            StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Unexpected active configuration. Expected " + configuration);
    }

    private static Dimension FindDimension(IModelDoc2 part, string name)
    {
        var dimension = part.Parameter(name) as Dimension;
        if (dimension == null)
            throw new InvalidOperationException("Missing dimension " + name);
        return dimension;
    }

    private static Dictionary<string, double> Measure(
        IModelDoc2 part, string[] names, double[] expected, double tolerance)
    {
        var readback = new Dictionary<string, double>();
        for (int i = 0; i < names.Length; i++)
        {
            double actual = FindDimension(part, names[i]).SystemValue / MetersPerMillimeter;
            if (Double.IsNaN(actual) || Math.Abs(expected[i] - actual) > tolerance)
                throw new InvalidOperationException("Dimension did not rebuild to the requested value "
                    + names[i] + ". Expected " + expected[i] + ", got " + actual);
            readback.Add(names[i], actual);
        }
        return readback;
    }

    public static Dictionary<string, object> Run(string source, string target, string neutral,
        string configuration, string[] names, double[] values, int expectedBodies, double tolerance)
    {
        if (File.Exists(target) || File.Exists(neutral))
            throw new IOException("Use a fresh target name or directory.");
        var app = (ISldWorks)Marshal.GetActiveObject("SldWorks.Application");
        var previous = app.IActiveDoc2 as IModelDoc2;
        string priorTitle = previous == null ? null : previous.GetTitle();
        File.Copy(source, target, false);
        File.SetAttributes(target, File.GetAttributes(target) & ~FileAttributes.ReadOnly);

        IModelDoc2 part = null;
        try
        {
            int openWarnings;
            part = OpenCopy(app, target, configuration, false, out openWarnings);
            CheckConfiguration(part, configuration);
            int activationError = 0;
            var active = app.ActivateDoc3(part.GetTitle(), false,
                (int)swRebuildOnActivation_e.swDontRebuildActiveDoc, ref activationError) as IModelDoc2;
            if (!SamePath(active, target))
                throw new InvalidOperationException("Active document is not the working copy.");

            for (int i = 0; i < names.Length; i++)
            {
                var dimension = FindDimension(part, names[i]);
                if (dimension.ReadOnly)
                    throw new InvalidOperationException("Dimension is read-only " + names[i]);
                int status = dimension.SetSystemValue3(values[i] * MetersPerMillimeter,
                    (int)swSetValueInConfiguration_e.swSetValue_InThisConfiguration, null);
                if (status != (int)swSetValueReturnStatus_e.swSetValue_Successful)
                    throw new InvalidOperationException("Dimension " + names[i] + " returned status " + status);
            }
            if (!part.ForceRebuild3(false))
                throw new InvalidOperationException("SOLIDWORKS rebuild failed.");
            Measure(part, names, values, tolerance);
            var solidBodies = ((IPartDoc)part).GetBodies2((int)swBodyType_e.swSolidBody, false) as Array;
            int count = solidBodies == null ? 0 : solidBodies.Length;
            if (count != expectedBodies)
                throw new InvalidOperationException("Unexpected solid body count " + count);

            part.ClearSelection2(true);
            int saveError = 0, saveWarning = 0;
            if (!part.Save3(SilentSave, ref saveError, ref saveWarning) || saveError != 0)
                throw new IOException("Save failed. Code " + saveError);
            int xError = 0, xWarning = 0;
            bool exported = part.Extension.SaveAs3(neutral, (int)swSaveAsVersion_e.swSaveAsCurrentVersion,
                SilentSave | (int)swSaveAsOptions_e.swSaveAsOptions_Copy, null, null, ref xError, ref xWarning);
            if (!exported || xError != 0 || !File.Exists(neutral) || new FileInfo(neutral).Length == 0)
                throw new IOException("Parasolid export failed. Code " + xError);

            app.CloseDoc(part.GetTitle());
            part = null;
            int reopenWarnings;
            part = OpenCopy(app, target, configuration, true, out reopenWarnings);
            CheckConfiguration(part, configuration);
            return new Dictionary<string, object>
            {
                { "configuration", part.ConfigurationManager.ActiveConfiguration.Name },
                { "solid_bodies", count },
                { "dimensions_mm", Measure(part, names, values, tolerance) },
                { "open_warning", openWarnings }, { "save_warning", saveWarning },
                { "neutral_warning", xWarning }, { "reopen_warning", reopenWarnings }
            };
        }
        finally
        {
            if (SamePath(part, target))
                app.CloseDoc(part.GetTitle());
            if (priorTitle != null)
            {
                int error = 0;
                app.ActivateDoc3(priorTitle, false, (int)swRebuildOnActivation_e.swDontRebuildActiveDoc, ref error);
            }
        }
    }
}

