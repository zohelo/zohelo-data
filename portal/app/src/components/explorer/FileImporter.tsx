import React, { useCallback, useState, useMemo, useRef, useEffect } from "react";
import { format } from "date-fns";
import {
  Upload,
  FileCheck,
  FileWarning,
  Loader2,
  X,
  FileIcon,
  Calendar,
  HardDrive,
  AlertTriangle,
  RefreshCw,
} from "lucide-react";
import { useDuckStore } from "@/store";
import {
  ACCEPTED_FILES,
  MAX_FILE_SIZE,
  csvOptionsOf,
  extensionOf,
  formatFileSize,
  getErrorSuggestion,
  importLocalFile,
  tableNameFault,
  tableNameOf,
  uploadError,
  validateFile,
  type CsvImportOptions,
  type FileImportState,
  type FileWithPreview,
  type ImportMode,
  type UploadError,
} from "./importLocal";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

const MAX_CONCURRENT_UPLOADS = 3;

interface FileImporterProps {
  isSheetOpen: boolean;
  setIsSheetOpen: (open: boolean) => void;
  context?: string;
}

interface FileDetailsProps {
  file: FileWithPreview;
  tableName: string;
  onTableNameChange: (name: string) => void;
  status: FileImportState;
  onRemove: () => void;
  onRetry: () => void;
  csvOptions?: CsvImportOptions;
  onCsvOptionsChange?: (options: CsvImportOptions) => void;
}

const getFileIcon = (fileType: string) => {
  const iconProps = { className: "w-8 h-8" };
  switch (fileType.toLowerCase()) {
    case "csv":
      return <FileIcon {...iconProps} color="#38A169" />;
    case "json":
      return <FileIcon {...iconProps} color="#D69E2E" />;
    case "parquet":
      return <FileIcon {...iconProps} color="#3182CE" />;
    case "arrow":
      return <FileIcon {...iconProps} color="#805AD5" />;
    case "duckdb":
      return <FileIcon {...iconProps} color="#ED8936" />;
    case "xlsx":
      return <FileIcon {...iconProps} color="#4299E1" />;
    default:
      return <FileIcon {...iconProps} color="#718096" />;
  }
};

const FileDetails: React.FC<FileDetailsProps> = ({
  file,
  tableName,
  onTableNameChange,
  status,
  onRemove,
  onRetry,
  csvOptions,
  onCsvOptionsChange,
}) => {
  const [showAdvancedOptions, setShowAdvancedOptions] = useState(false);
  const fileType = extensionOf(file.name);
  const lastModified = new Date(file.lastModified);
  const isCsvFile = fileType === "csv";

  const tableNameError = useMemo(() => tableNameFault(tableName), [tableName]);

  // Handle CSV option changes
  const handleCsvOptionChange = (
    key: keyof CsvImportOptions,
    value: string | boolean | number | undefined
  ) => {
    if (onCsvOptionsChange && csvOptions) {
      onCsvOptionsChange({
        ...csvOptions,
        [key]: value,
      });
    }
  };

  return (
    <div className="rounded-lg border p-4 shadow-sm">
      <div className="flex items-start gap-4">
        <div className="flex-shrink-0">{getFileIcon(fileType)}</div>

        <div className="flex-grow space-y-3">
          <div className="flex items-start justify-between">
            <div>
              <h3 className="font-medium text-lg">{file.name}</h3>
              <div className="flex items-center gap-4 text-sm text-gray-600 mt-1">
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger className="flex items-center gap-1">
                      <HardDrive className="w-4 h-4" />
                      {formatFileSize(file.size)}
                    </TooltipTrigger>
                    <TooltipContent>File size</TooltipContent>
                  </Tooltip>
                </TooltipProvider>

                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger className="flex items-center gap-1">
                      <Calendar className="w-4 h-4" />
                      {format(lastModified, "MMM dd, yyyy")}
                    </TooltipTrigger>
                    <TooltipContent>Last modified</TooltipContent>
                  </Tooltip>
                </TooltipProvider>

                <span className="uppercase px-2 py-0.5 rounded text-xs">{fileType}</span>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {status.status === "error" && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={onRetry}
                  className="text-gray-500 hover:text-gray-700"
                >
                  <RefreshCw className="w-4 h-4" />
                </Button>
              )}
              <Button
                variant="ghost"
                size="sm"
                onClick={onRemove}
                className="text-gray-500 hover:text-gray-700"
              >
                <X className="w-4 h-4" />
              </Button>
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor={`table-${file.name}`}>Table Name</Label>
            <Input
              id={`table-${file.name}`}
              value={tableName}
              required
              onChange={(e) => onTableNameChange(e.target.value)}
              placeholder="Enter table name"
              className="max-w-md p-2 ml-1"
              disabled={status.status === "uploading" || status.status === "processing"}
            />
            {tableNameError && <p className="text-sm text-red-500">{tableNameError}</p>}
            <p className="text-sm text-gray-500">
              This name will be used to reference the table in SQL queries
            </p>
          </div>

          {/* CSV import options */}
          {isCsvFile && csvOptions && (
            <div className="mt-4 space-y-3">
              <div className="flex justify-between items-center">
                <h4 className="font-medium text-sm">CSV Import Options</h4>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setShowAdvancedOptions(!showAdvancedOptions)}
                >
                  {showAdvancedOptions ? "Hide Options" : "Show Options"}
                </Button>
              </div>

              {showAdvancedOptions && (
                <div className="p-3 rounded-md space-y-3">
                  <div className="grid grid-cols-2 gap-2">
                    <div className="flex items-center space-x-2">
                      <input
                        type="checkbox"
                        id={`header-${file.name}`}
                        checked={csvOptions.header}
                        onChange={(e) => handleCsvOptionChange("header", e.target.checked)}
                        disabled={status.status === "uploading" || status.status === "processing"}
                        className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary"
                      />
                      <Label htmlFor={`header-${file.name}`} className="text-sm">
                        Has header row
                      </Label>
                    </div>

                    <div className="flex items-center space-x-2">
                      <input
                        type="checkbox"
                        id={`auto-detect-${file.name}`}
                        checked={csvOptions.autoDetect}
                        onChange={(e) => handleCsvOptionChange("autoDetect", e.target.checked)}
                        disabled={status.status === "uploading" || status.status === "processing"}
                        className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary"
                      />
                      <Label htmlFor={`auto-detect-${file.name}`} className="text-sm">
                        Auto-detect types
                      </Label>
                    </div>

                    <div className="flex items-center space-x-2">
                      <input
                        type="checkbox"
                        id={`ignore-errors-${file.name}`}
                        checked={csvOptions.ignoreErrors}
                        onChange={(e) => handleCsvOptionChange("ignoreErrors", e.target.checked)}
                        disabled={status.status === "uploading" || status.status === "processing"}
                        className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary"
                      />
                      <Label htmlFor={`ignore-errors-${file.name}`} className="text-sm">
                        Ignore errors
                      </Label>
                    </div>

                    <div className="flex items-center space-x-2">
                      <input
                        type="checkbox"
                        id={`null-padding-${file.name}`}
                        checked={csvOptions.nullPadding}
                        onChange={(e) => handleCsvOptionChange("nullPadding", e.target.checked)}
                        disabled={status.status === "uploading" || status.status === "processing"}
                        className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary"
                      />
                      <Label htmlFor={`null-padding-${file.name}`} className="text-sm">
                        Pad missing columns
                      </Label>
                    </div>
                  </div>

                  <div className="space-y-1">
                    <Label htmlFor={`delimiter-${file.name}`} className="text-sm">
                      Delimiter
                    </Label>
                    <div className="max-w-xs">
                      <Input
                        id={`delimiter-${file.name}`}
                        value={csvOptions.delimiter}
                        onChange={(e) => handleCsvOptionChange("delimiter", e.target.value)}
                        placeholder="Delimiter character"
                        className="h-8"
                        disabled={status.status === "uploading" || status.status === "processing"}
                      />
                    </div>
                    <p className="text-xs text-gray-500">
                      Common values: , (comma), ; (semicolon), tab, pipe (|)
                    </p>
                  </div>

                  {/* Advanced CSV Options */}
                  <div className="space-y-3 pt-3 border-t">
                    <h5 className="font-medium text-sm text-muted-foreground">Advanced Options</h5>

                    <div className="grid grid-cols-2 gap-3">
                      <div className="space-y-1">
                        <Label htmlFor={`quote-${file.name}`} className="text-xs">
                          Quote Character
                        </Label>
                        <Input
                          id={`quote-${file.name}`}
                          value={csvOptions.quote || ""}
                          onChange={(e) => handleCsvOptionChange("quote", e.target.value)}
                          placeholder={`" (default)`}
                          className="h-8 text-xs"
                          disabled={status.status === "uploading" || status.status === "processing"}
                        />
                      </div>

                      <div className="space-y-1">
                        <Label htmlFor={`escape-${file.name}`} className="text-xs">
                          Escape Character
                        </Label>
                        <Input
                          id={`escape-${file.name}`}
                          value={csvOptions.escape || ""}
                          onChange={(e) => handleCsvOptionChange("escape", e.target.value)}
                          placeholder={`" (default)`}
                          className="h-8 text-xs"
                          disabled={status.status === "uploading" || status.status === "processing"}
                        />
                      </div>

                      <div className="space-y-1">
                        <Label htmlFor={`skip-${file.name}`} className="text-xs">
                          Skip Rows
                        </Label>
                        <Input
                          id={`skip-${file.name}`}
                          type="number"
                          min="0"
                          value={csvOptions.skip || ""}
                          onChange={(e) =>
                            handleCsvOptionChange("skip", parseInt(e.target.value, 10) || undefined)
                          }
                          placeholder="0"
                          className="h-8 text-xs"
                          disabled={status.status === "uploading" || status.status === "processing"}
                        />
                      </div>

                      <div className="space-y-1">
                        <Label htmlFor={`sample-size-${file.name}`} className="text-xs">
                          Sample Size
                        </Label>
                        <Input
                          id={`sample-size-${file.name}`}
                          type="number"
                          min="1"
                          value={csvOptions.sampleSize || ""}
                          onChange={(e) =>
                            handleCsvOptionChange(
                              "sampleSize",
                              parseInt(e.target.value, 10) || undefined
                            )
                          }
                          placeholder="Auto"
                          className="h-8 text-xs"
                          disabled={status.status === "uploading" || status.status === "processing"}
                        />
                      </div>
                    </div>

                    <div className="space-y-1">
                      <Label htmlFor={`null-str-${file.name}`} className="text-xs">
                        NULL String
                      </Label>
                      <Input
                        id={`null-str-${file.name}`}
                        value={csvOptions.nullStr || ""}
                        onChange={(e) => handleCsvOptionChange("nullStr", e.target.value)}
                        placeholder="Empty values treated as NULL"
                        className="h-8 text-xs"
                        disabled={status.status === "uploading" || status.status === "processing"}
                      />
                      <p className="text-xs text-muted-foreground">
                        Values matching this string will be treated as NULL
                      </p>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div className="space-y-1">
                        <Label htmlFor={`date-format-${file.name}`} className="text-xs">
                          Date Format
                        </Label>
                        <Input
                          id={`date-format-${file.name}`}
                          value={csvOptions.dateFormat || ""}
                          onChange={(e) => handleCsvOptionChange("dateFormat", e.target.value)}
                          placeholder="ISO 8601"
                          className="h-8 text-xs"
                          disabled={status.status === "uploading" || status.status === "processing"}
                        />
                      </div>

                      <div className="space-y-1">
                        <Label htmlFor={`timestamp-format-${file.name}`} className="text-xs">
                          Timestamp Format
                        </Label>
                        <Input
                          id={`timestamp-format-${file.name}`}
                          value={csvOptions.timestampFormat || ""}
                          onChange={(e) => handleCsvOptionChange("timestampFormat", e.target.value)}
                          placeholder="ISO 8601"
                          className="h-8 text-xs"
                          disabled={status.status === "uploading" || status.status === "processing"}
                        />
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {status.status === "uploading" && status.progress !== undefined && (
            <div className="flex flex-col space-y-2">
              <span className="text-sm text-gray-500">Uploading... {status.progress}%</span>
              <Progress value={status.progress} />
            </div>
          )}

          {status.status === "success" && (
            <div className="flex items-center gap-2 text-green-600 bg-green-50 p-2 rounded max-w-md ">
              <FileCheck className="w-4 h-4" />
              <span className="text-sm">Successfully imported</span>
            </div>
          )}

          {status.status === "error" && status.error && (
            <div className="flex items-center gap-2 text-red-600 bg-red-500/20 p-2 rounded max-w-md">
              <FileWarning className="w-4 h-4" />
              <span className="text-xs">{status.error}</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

const FileImporter: React.FC<FileImporterProps> = ({ isSheetOpen, setIsSheetOpen }) => {
  const importFile = useDuckStore((s) => s.importFile);
  const [files, setFiles] = useState<FileWithPreview[]>([]);
  const [tableNames, setTableNames] = useState<Record<string, string>>({});
  const [isUploading, setIsUploading] = useState(false);
  const [errors, setErrors] = useState<UploadError[]>([]);
  const [importStates, setImportStates] = useState<Record<string, FileImportState>>({});
  const [csvOptions, setCsvOptions] = useState<Record<string, CsvImportOptions>>({});
  const [isDragActive, setIsDragActive] = useState(false);
  const [importMode, setImportMode] = useState<ImportMode>("table");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const hasFilesToImport = useMemo(() => files.length > 0, [files]);

  const allFilesSuccess = useMemo(() => {
    if (!files.length) return false;
    return files.every((file) => importStates[file.name]?.status === "success");
  }, [files, importStates]);

  const updateImportState = (fileName: string, state: Partial<FileImportState>) => {
    setImportStates((prev) => ({
      ...prev,
      [fileName]: {
        ...prev[fileName],
        ...state,
      },
    }));
  };

  const onFileChange = useCallback(
    (newFiles: File[]) => {
      setErrors([]);
      const newErrors: UploadError[] = [];
      const validFiles: FileWithPreview[] = [];

      newFiles.forEach((file) => {
        const fileErrors = validateFile(file);
        if (fileErrors.length > 0) {
          fileErrors.forEach((fault) => toast.error(fault.message));
          newErrors.push(...fileErrors);
        } else {
          validFiles.push(
            Object.assign(file, {
              preview: URL.createObjectURL(file),
            })
          );
        }
      });

      if (newErrors.length > 0) {
        setErrors(newErrors);
      }

      setFiles((prevFiles) => [...prevFiles, ...validFiles]);

      setTableNames((prev) => ({
        ...prev,
        ...Object.fromEntries(validFiles.map((file) => [file.name, tableNameOf(file.name)])),
      }));

      // Options to begin with for the CSV files
      const newCsvOptions = validFiles.reduce<Record<string, CsvImportOptions>>((acc, file) => {
        const options = csvOptionsOf(file.name);
        if (options) acc[file.name] = options;
        return acc;
      }, {});
      setCsvOptions((prev) => ({ ...prev, ...newCsvOptions }));

      const initialImportStates = validFiles.reduce<Record<string, FileImportState>>(
        (acc, file) => {
          acc[file.name] = {
            fileName: file.name,
            status: "pending",
          };
          return acc;
        },
        {}
      );

      setImportStates((prev) => ({ ...prev, ...initialImportStates }));
    },
    [toast]
  );

  const handleDrop = useCallback(
    (event: React.DragEvent<HTMLDivElement>) => {
      event.preventDefault();
      setIsDragActive(false);
      if (!event.dataTransfer.files || event.dataTransfer.files.length === 0) return;
      onFileChange(Array.from(event.dataTransfer.files));
    },
    [onFileChange]
  );

  const handleDragOver = useCallback((event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragActive(true);
  }, []);

  const handleDragLeave = useCallback((event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragActive(false);
  }, []);

  const handleFileInputChange = useCallback(
    (event: React.ChangeEvent<HTMLInputElement>) => {
      if (event.target.files && event.target.files.length > 0) {
        onFileChange(Array.from(event.target.files));
      }
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    },
    [onFileChange]
  );

  const handleFileUpload = async () => {
    setIsUploading(true);
    setErrors([]);

    try {
      const uploadPromises = files.map(async (file) => {
        const state = importStates[file.name];
        if (state?.status === "success") return;

        const cleanTableName = tableNames[file.name];
        const nameFault = tableNameFault(cleanTableName);
        if (nameFault) {
          setErrors((prev) => [...prev, uploadError(nameFault, file.name)]);
          updateImportState(file.name, { status: "error", error: nameFault });
          toast.error(`Invalid table name for ${file.name}`);
          return;
        }

        updateImportState(file.name, { status: "processing" });

        try {
          await importLocalFile(
            importFile,
            file,
            cleanTableName,
            importMode,
            csvOptions[file.name]
          );
          updateImportState(file.name, { status: "success" });
          toast.success(`Successfully imported ${file.name}`);
        } catch (e) {
          const errorMessage = e instanceof Error ? e.message : "Unknown error";
          updateImportState(file.name, {
            status: "error",
            error: errorMessage,
          });
          setErrors((prev) => [
            ...prev,
            uploadError(
              errorMessage,
              errorMessage === "File processing aborted" ? undefined : file.name
            ),
          ]);
          toast.error(`Error importing ${file.name}`);
        }
      });

      // Run promises with concurrency control
      const concurrencyQueue = [];
      for (let i = 0; i < uploadPromises.length; i += MAX_CONCURRENT_UPLOADS) {
        const chunk = uploadPromises.slice(i, i + MAX_CONCURRENT_UPLOADS);
        concurrencyQueue.push(Promise.all(chunk));
      }

      await Promise.all(concurrencyQueue);

      if (allFilesSuccess) {
        setIsSheetOpen(false);
        setFiles([]);
        setTableNames({});
        setImportStates({});
        toast.success("All files imported successfully");
      }
    } catch (e) {
      console.error("Error uploading: ", e);
      toast.error("Error uploading files");
    } finally {
      setIsUploading(false);
    }
  };

  const handleCancelUpload = useCallback(() => {
    abortControllerRef.current?.abort();
    setIsUploading(false);
    toast.warning("Upload cancelled");
  }, [toast]);

  const removeFile = useCallback(
    (fileName: string) => {
      setFiles((prev) => prev.filter((file) => file.name !== fileName));
      setTableNames((prev) => {
        const newNames = { ...prev };
        delete newNames[fileName];
        return newNames;
      });
      setErrors((prev) => prev.filter((error) => error.file !== fileName));
      setImportStates((prev) => {
        const newStates = { ...prev };
        delete newStates[fileName];
        return newStates;
      });

      const file = files.find((f) => f.name === fileName);
      if (file?.preview) {
        URL.revokeObjectURL(file.preview);
      }

      toast.info(`Removed ${fileName}`);
    },
    [files, toast]
  );

  const retryFileUpload = useCallback(
    (fileName: string) => {
      setImportStates((prev) => ({
        ...prev,
        [fileName]: {
          ...prev[fileName],
          status: "pending",
          error: undefined,
        },
      }));
      toast.info(`Retrying upload for ${fileName}`);
    },
    [toast]
  );

  useEffect(() => {
    return () => {
      files.forEach((file) => {
        if (file.preview) {
          URL.revokeObjectURL(file.preview);
        }
      });
    };
  }, [files]);

  return (
    <Sheet open={isSheetOpen} onOpenChange={setIsSheetOpen}>
      <SheetContent className="xl:w-[800px] sm:w-full sm:max-w-full overflow-y-auto">
        <SheetHeader>
          <SheetTitle>Import Data</SheetTitle>
        </SheetHeader>
        <Separator className="my-4" />

        <div className="space-y-4">
          <h3 className="font-medium text-lg">From this computer</h3>
          <div
            onDrop={handleDrop}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            className={cn(
              "border-2 border-dashed rounded-lg p-8 text-center cursor-pointer",
              "transition-colors duration-200 min-h-[200px] flex flex-col items-center justify-center",
              isDragActive
                ? "border-primary bg-primary/10"
                : "border-gray-300 hover:border-primary hover:bg-primary/10"
            )}
          >
            <Input
              type="file"
              multiple
              hidden
              ref={fileInputRef}
              accept={ACCEPTED_FILES}
              onChange={handleFileInputChange}
            />
            <Upload
              className={cn(
                "w-12 h-12 mb-4 mt-4",
                isDragActive ? "text-accent" : "text-muted-foreground"
              )}
            />
            {isDragActive ? (
              <p className="text-blue-500 font-medium">Drop the files here ...</p>
            ) : (
              <>
                <div className="space-y-2">
                  <p className="font-medium">Drag & drop files here, or</p>
                  <Button variant="outline" onClick={() => fileInputRef.current?.click()}>
                    Select Files
                  </Button>
                  <p className="text-sm text-gray-500">
                    Supported formats: CSV, JSON, Parquet, Arrow and DuckDB
                  </p>
                  <p className="text-xs text-gray-400">
                    Maximum file size: {formatFileSize(MAX_FILE_SIZE)}
                  </p>
                </div>
              </>
            )}
          </div>

          {hasFilesToImport && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-medium text-lg">Files to Import</h3>
                <div className="flex items-center gap-2">
                  <span className="text-sm text-muted-foreground">Mode:</span>
                  <div className="flex rounded-md border">
                    <Button
                      variant={importMode === "table" ? "default" : "ghost"}
                      size="sm"
                      className="rounded-r-none h-7 text-xs"
                      onClick={() => setImportMode("table")}
                    >
                      Import (Table)
                    </Button>
                    <Button
                      variant={importMode === "view" ? "default" : "ghost"}
                      size="sm"
                      className="rounded-l-none h-7 text-xs"
                      onClick={() => setImportMode("view")}
                    >
                      Link (View)
                    </Button>
                  </div>
                </div>
              </div>
              {importMode === "view" && (
                <p className="text-xs text-muted-foreground">
                  Views reference the original file without copying data. Queries re-read the file
                  each time, using less memory but may be slower.
                </p>
              )}
              <div className="space-y-3">
                {files.map((file) => {
                  const fileType = extensionOf(file.name);
                  const isCsvFile = fileType === "csv";

                  return (
                    <FileDetails
                      key={file.name}
                      file={file}
                      tableName={tableNames[file.name] || ""}
                      onTableNameChange={(name) =>
                        setTableNames((prev) => ({
                          ...prev,
                          [file.name]: name,
                        }))
                      }
                      status={
                        importStates[file.name] || {
                          fileName: file.name,
                          status: "pending",
                        }
                      }
                      csvOptions={isCsvFile ? csvOptions[file.name] : undefined}
                      onCsvOptionsChange={
                        isCsvFile
                          ? (options) =>
                              setCsvOptions((prev) => ({
                                ...prev,
                                [file.name]: options,
                              }))
                          : undefined
                      }
                      onRemove={() => removeFile(file.name)}
                      onRetry={() => retryFileUpload(file.name)}
                    />
                  );
                })}
              </div>
            </div>
          )}

          {errors.length > 0 && (
            <div className="space-y-2">
              {errors.map((error) => {
                const suggestion = getErrorSuggestion(error.message);
                return (
                  <Alert
                    key={error.id}
                    variant={error.severity === "error" ? "destructive" : "default"}
                  >
                    <AlertTitle className="flex items-center gap-2">
                      {error.severity === "error" ? (
                        <AlertTriangle className="h-4 w-4" />
                      ) : (
                        <FileWarning className="h-4 w-4" />
                      )}
                      {error.severity === "error" ? "Error" : "Warning"}
                    </AlertTitle>
                    <AlertDescription>
                      <div className="space-y-2">
                        <p>{error.file ? `${error.file}: ${error.message}` : error.message}</p>
                        {suggestion && (
                          <p className="text-sm opacity-90 border-t pt-2 mt-2">
                            <strong>Suggestion:</strong> {suggestion}
                          </p>
                        )}
                      </div>
                    </AlertDescription>
                  </Alert>
                );
              })}
            </div>
          )}

          {hasFilesToImport && (
            <div className="flex gap-2">
              <Button onClick={handleFileUpload} disabled={isUploading} className="flex-1">
                {isUploading ? (
                  <>
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                    Importing Files...
                  </>
                ) : (
                  <>
                    <Upload className="w-4 h-4 mr-2" />
                    Import {files.length} {files.length === 1 ? "File" : "Files"}
                  </>
                )}
              </Button>

              {isUploading && (
                <Button
                  variant="destructive"
                  onClick={handleCancelUpload}
                  className="whitespace-nowrap"
                >
                  <X className="w-4 h-4 mr-2" />
                  Cancel
                </Button>
              )}
            </div>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
};

export default FileImporter;
