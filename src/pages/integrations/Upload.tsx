import { useState } from 'react'
import { Upload, FileSpreadsheet, Check, AlertTriangle, Loader2 } from 'lucide-react'
import { api } from '../../api/client'

interface ColumnResult {
  name: string
  data_type: string
  null_pct: number
  unique_pct: number
}

interface UploadResult {
  source_id: string
  asset_id: string
  filename: string
  row_count: number
  column_count: number
  columns: ColumnResult[]
  profiled_at: string
}

export default function UploadPage() {
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [result, setResult] = useState<UploadResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  function showToast(msg: string) { setToast(msg); setTimeout(() => setToast(null), 3000) }

  async function handleFile(file: File) {
    const ext = file.name.split('.').pop()?.toLowerCase()
    if (!ext || !['csv', 'tsv', 'parquet'].includes(ext)) {
      setError('Only CSV, TSV, and Parquet files are supported')
      return
    }

    setUploading(true)
    setError(null)
    setResult(null)

    try {
      const res = await api.uploadCsv(file)
      setResult(res)
      showToast(`Uploaded and profiled ${res.row_count.toLocaleString()} rows`)
    } catch (e: any) {
      setError(e.message || 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  function onDrop(e: React.DragEvent) {
    e.preventDefault()
    setDragging(false)
    const file = e.dataTransfer.files[0]
    if (file) handleFile(file)
  }

  function onFileSelect(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (file) handleFile(file)
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs text-muted mb-1">Integrations &gt; Upload Dataset</p>
        <h1 className="text-2xl font-bold text-primary">Upload Dataset</h1>
        <p className="text-sm text-muted mt-1">Upload a CSV, TSV, or Parquet file to profile and monitor</p>
      </div>

      <div
        className={`border-2 border-dashed rounded-card p-12 text-center transition-colors ${
          dragging ? 'border-accent bg-accent/5' : 'border-border hover:border-accent/50'
        }`}
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        {uploading ? (
          <div className="flex flex-col items-center gap-3">
            <Loader2 size={48} className="text-accent animate-spin" />
            <p className="text-lg font-semibold">Uploading and profiling...</p>
            <p className="text-sm text-muted">Schema inference, statistical profiling, anomaly detection</p>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-3">
            <Upload size={48} className="text-muted" />
            <p className="text-lg font-semibold">Drop a file here or click to browse</p>
            <p className="text-sm text-muted">Supports CSV, TSV, and Parquet files</p>
            <label className="mt-2 px-4 py-2 bg-accent text-white rounded-card cursor-pointer hover:bg-accent/90 text-sm font-medium">
              Browse Files
              <input type="file" accept=".csv,.tsv,.parquet" className="hidden" onChange={onFileSelect} />
            </label>
          </div>
        )}
      </div>

      {error && (
        <div className="bg-danger/10 border border-danger/20 rounded-card p-4 flex items-center gap-2 text-danger text-sm">
          <AlertTriangle size={16} />
          {error}
        </div>
      )}

      {result && (
        <div className="bg-surface border border-border rounded-card overflow-hidden">
          <div className="p-4 border-b border-border flex items-center gap-3">
            <FileSpreadsheet size={20} className="text-accent" />
            <div>
              <h3 className="font-semibold text-primary">{result.filename}</h3>
              <p className="text-xs text-muted">
                {result.row_count.toLocaleString()} rows · {result.column_count} columns · Profiled at {new Date(result.profiled_at).toLocaleTimeString()}
              </p>
            </div>
          </div>

          <table className="w-full text-sm">
            <thead>
              <tr className="bg-muted/5 text-left">
                <th className="px-4 py-2 font-medium text-muted">Column</th>
                <th className="px-4 py-2 font-medium text-muted">Type</th>
                <th className="px-4 py-2 font-medium text-muted">Null %</th>
                <th className="px-4 py-2 font-medium text-muted">Unique %</th>
              </tr>
            </thead>
            <tbody>
              {result.columns.map((col) => (
                <tr key={col.name} className="border-t border-border">
                  <td className="px-4 py-2 font-mono text-xs">{col.name}</td>
                  <td className="px-4 py-2 text-muted">{col.data_type}</td>
                  <td className="px-4 py-2">
                    <span className={col.null_pct > 10 ? 'text-danger' : col.null_pct > 0 ? 'text-warning' : 'text-success'}>
                      {col.null_pct}%
                    </span>
                  </td>
                  <td className="px-4 py-2 text-muted">{col.unique_pct}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {toast && (
        <div className="fixed top-4 right-4 z-50 bg-charcoal text-white px-4 py-2.5 rounded-card shadow-lg flex items-center gap-2 text-sm">
          <Check size={16} className="text-success" /> {toast}
        </div>
      )}
    </div>
  )
}
