package org.beliefnav.belief.linalg

import kotlin.math.abs

/** A small immutable dense matrix stored row by row (the filter needs at most 4x4). */
class Mat(
    val rows: Int,
    val cols: Int,
    private val a: DoubleArray,
) {
    init {
        require(a.size == rows * cols) { "Mat($rows x $cols) needs ${rows * cols} values" }
    }

    operator fun get(
        r: Int,
        c: Int,
    ): Double = a[r * cols + c]

    operator fun plus(o: Mat): Mat = zip(o) { x, y -> x + y }

    operator fun minus(o: Mat): Mat = zip(o) { x, y -> x - y }

    operator fun times(s: Double): Mat = Mat(rows, cols, DoubleArray(a.size) { a[it] * s })

    operator fun times(o: Mat): Mat {
        require(cols == o.rows) { "shape mismatch ${rows}x$cols times ${o.rows}x${o.cols}" }
        val out = DoubleArray(rows * o.cols)
        for (r in 0 until rows) {
            for (k in 0 until cols) {
                val x = a[r * cols + k]
                if (x == 0.0) continue
                for (c in 0 until o.cols) out[r * o.cols + c] += x * o[k, c]
            }
        }
        return Mat(rows, o.cols, out)
    }

    operator fun times(v: DoubleArray): DoubleArray {
        require(cols == v.size) { "shape mismatch ${rows}x$cols times ${v.size}" }
        return DoubleArray(rows) { r -> (0 until cols).sumOf { c -> a[r * cols + c] * v[c] } }
    }

    fun transpose(): Mat = Mat(cols, rows, DoubleArray(a.size) { i -> a[(i % rows) * cols + i / rows] })

    /** (A + A^T) / 2, to keep covariances symmetric under rounding. */
    fun symmetrized(): Mat = (this + transpose()) * 0.5

    /** Inverse by Gauss-Jordan elimination with partial pivoting. */
    fun inverse(): Mat {
        require(rows == cols) { "only square matrices invert" }
        val n = rows
        val m = a.copyOf()
        val inv = identity(n).a.copyOf()
        for (col in 0 until n) {
            var pivot = col
            for (r in col + 1 until n) if (abs(m[r * n + col]) > abs(m[pivot * n + col])) pivot = r
            if (abs(m[pivot * n + col]) < SINGULAR) throw ArithmeticException("singular matrix")
            if (pivot != col) {
                swapRows(m, n, pivot, col)
                swapRows(inv, n, pivot, col)
            }
            val d = m[col * n + col]
            for (c in 0 until n) {
                m[col * n + c] /= d
                inv[col * n + c] /= d
            }
            for (r in 0 until n) {
                if (r == col) continue
                val f = m[r * n + col]
                if (f == 0.0) continue
                for (c in 0 until n) {
                    m[r * n + c] -= f * m[col * n + c]
                    inv[r * n + c] -= f * inv[col * n + c]
                }
            }
        }
        return Mat(n, n, inv)
    }

    /** Determinant by elimination with partial pivoting. */
    fun determinant(): Double {
        require(rows == cols) { "only square matrices have a determinant" }
        val n = rows
        val m = a.copyOf()
        var det = 1.0
        for (col in 0 until n) {
            var pivot = col
            for (r in col + 1 until n) if (abs(m[r * n + col]) > abs(m[pivot * n + col])) pivot = r
            if (m[pivot * n + col] == 0.0) return 0.0
            if (pivot != col) {
                swapRows(m, n, pivot, col)
                det = -det
            }
            det *= m[col * n + col]
            for (r in col + 1 until n) {
                val f = m[r * n + col] / m[col * n + col]
                for (c in col until n) m[r * n + c] -= f * m[col * n + c]
            }
        }
        return det
    }

    fun toRowMajor(): DoubleArray = a.copyOf()

    fun diagonal(): DoubleArray = DoubleArray(minOf(rows, cols)) { a[it * cols + it] }

    private fun zip(
        o: Mat,
        f: (Double, Double) -> Double,
    ): Mat {
        require(rows == o.rows && cols == o.cols) { "shape mismatch" }
        return Mat(rows, cols, DoubleArray(a.size) { f(a[it], o.a[it]) })
    }

    override fun toString(): String = "Mat($rows x $cols: ${a.joinToString()})"

    companion object {
        private const val SINGULAR = 1e-300

        fun identity(n: Int): Mat = diag(DoubleArray(n) { 1.0 })

        fun zeros(
            rows: Int,
            cols: Int,
        ): Mat = Mat(rows, cols, DoubleArray(rows * cols))

        fun diag(d: DoubleArray): Mat {
            val n = d.size
            return Mat(n, n, DoubleArray(n * n) { if (it / n == it % n) d[it / n] else 0.0 })
        }

        fun of(vararg rows: DoubleArray): Mat {
            val c = rows.first().size
            require(rows.all { it.size == c }) { "ragged rows" }
            return Mat(rows.size, c, rows.flatMap { it.asIterable() }.toDoubleArray())
        }

        private fun swapRows(
            m: DoubleArray,
            n: Int,
            i: Int,
            j: Int,
        ) {
            for (c in 0 until n) {
                val t = m[i * n + c]
                m[i * n + c] = m[j * n + c]
                m[j * n + c] = t
            }
        }
    }
}
