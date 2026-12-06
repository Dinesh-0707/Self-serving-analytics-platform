/**
 * Pyodide is Python compiled to WebAssembly. Its files come from a public CDN the first time
 * and are then cached by the browser. Version 314 ships Python 3.14 with pandas and DuckDB.
 * Override the address with VITE_PYODIDE_URL (it must end with a slash).
 */
export const PYODIDE_VERSION = '314.0.8'
export const PYODIDE_URL: string = import.meta.env.VITE_PYODIDE_URL || `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`
/** Python packages the engine needs, published for Pyodide. DuckDB is not needed in the browser. */
export const PYTHON_PACKAGES = ['pandas']
