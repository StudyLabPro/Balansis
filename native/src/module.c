/* Copyright (c) 2024-2026 Andrey Tikhonov (XTeam-Pro).
 * AGPL-3.0-only OR commercial license; see LICENSING.md. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <string.h>
#include <stdint.h>
#include "neumaier.h"
#include "exact_dot.h"

/* Kernels below this length keep the GIL: releasing and reacquiring it costs
 * more than the work. Longer loops run without the GIL. The Py_buffer views
 * stay held, so the memory cannot be freed or resized meanwhile; a concurrent
 * writer can change the result but every kernel only indexes by position and
 * by 11-bit exponent fields, so no access can leave the buffers or scratch. */
#define BALANSIS_NOGIL_MIN 2048

#define RUN_KERNEL(LENGTH, STATUS, CALL)                \
    do {                                                \
        if ((LENGTH) >= BALANSIS_NOGIL_MIN) {           \
            Py_BEGIN_ALLOW_THREADS                      \
            (STATUS) = (CALL);                          \
            Py_END_ALLOW_THREADS                        \
        } else {                                        \
            (STATUS) = (CALL);                          \
        }                                               \
    } while (0)

static int get_double_buffer(PyObject *input, Py_buffer *view)
{
    if (PyObject_GetBuffer(input, view, PyBUF_FORMAT | PyBUF_STRIDES) < 0)
        return -1;
    int native_double = view->format &&
        (!strcmp(view->format, "d") || !strcmp(view->format, "@d") ||
         !strcmp(view->format, "=d"));
    if (view->ndim != 1 || view->itemsize != sizeof(double) || !native_double ||
        !PyBuffer_IsContiguous(view, 'C') || view->suboffsets != NULL ||
        view->len < 0 || view->len % sizeof(double) != 0) {
        PyBuffer_Release(view);
        PyErr_SetString(PyExc_ValueError,
            "expected a one-dimensional contiguous native float64 buffer");
        return -1;
    }
    return 0;
}

static PyObject *neumaier_sum(PyObject *self, PyObject *input)
{
    (void)self;
    Py_buffer view;
    if (get_double_buffer(input, &view) < 0) return NULL;
    double result = 0.0, compensation = 0.0;
    size_t n = (size_t)(view.len / sizeof(double));
    enum balansis_sum_status status;
    RUN_KERNEL(n, status, balansis_neumaier_sum(view.buf, n, &result, &compensation));
    PyBuffer_Release(&view);
    if (status == BALANSIS_SUM_NONFINITE) {
        PyErr_SetString(PyExc_ValueError, "sum_array requires finite values");
        return NULL;
    }
    if (status == BALANSIS_SUM_OVERFLOW) {
        PyErr_SetString(PyExc_OverflowError, "compensated sum overflowed float64");
        return NULL;
    }
    return Py_BuildValue("(dd)", result, compensation);
}

typedef enum balansis_sum_status (*dot_kernel)(
    const void *, const void *, size_t, double *);
typedef enum balansis_sum_status (*sum_kernel)(const void *, size_t, double *);

static PyObject *status_error(enum balansis_sum_status status, const char *what)
{
    if (status == BALANSIS_SUM_NONFINITE)
        PyErr_Format(PyExc_ValueError, "%s requires finite values", what);
    else
        PyErr_Format(PyExc_OverflowError, "rounded %s overflowed float64", what);
    return NULL;
}

static PyObject *run_dot(PyObject *args, const char *format, dot_kernel kernel)
{
    PyObject *left, *right;
    if (!PyArg_ParseTuple(args, format, &left, &right)) return NULL;
    Py_buffer a, b;
    if (get_double_buffer(left, &a) < 0) return NULL;
    if (get_double_buffer(right, &b) < 0) {
        PyBuffer_Release(&a);
        return NULL;
    }
    if (a.len != b.len) {
        PyBuffer_Release(&a);
        PyBuffer_Release(&b);
        PyErr_SetString(PyExc_ValueError, "dot_array requires equal lengths");
        return NULL;
    }
    double result = 0.0;
    size_t n = (size_t)(a.len / sizeof(double));
    enum balansis_sum_status status;
    RUN_KERNEL(n, status, kernel(a.buf, b.buf, n, &result));
    PyBuffer_Release(&a);
    PyBuffer_Release(&b);
    if (status != BALANSIS_SUM_OK) return status_error(status, "dot_array");
    return PyFloat_FromDouble(result);
}

static PyObject *run_sum(PyObject *input, sum_kernel kernel)
{
    Py_buffer view;
    if (get_double_buffer(input, &view) < 0) return NULL;
    double result = 0.0;
    size_t n = (size_t)(view.len / sizeof(double));
    enum balansis_sum_status status;
    RUN_KERNEL(n, status, kernel(view.buf, n, &result));
    PyBuffer_Release(&view);
    if (status != BALANSIS_SUM_OK) return status_error(status, "exact_sum");
    return PyFloat_FromDouble(result);
}

static PyObject *exact_dot(PyObject *self, PyObject *args)
{
    (void)self;
    return run_dot(args, "OO:exact_dot", balansis_exact_dot);
}

static PyObject *exact_dot_v1(PyObject *self, PyObject *args)
{
    (void)self;
    return run_dot(args, "OO:exact_dot_v1", balansis_exact_dot_v1);
}

static PyObject *exact_sum(PyObject *self, PyObject *input)
{
    (void)self;
    return run_sum(input, balansis_exact_sum);
}

static PyObject *exact_sum_v1(PyObject *self, PyObject *input)
{
    (void)self;
    return run_sum(input, balansis_exact_sum_v1);
}

static PyObject *gram_pair(PyObject *self, PyObject *args)
{
    (void)self;
    PyObject *left, *right;
    if (!PyArg_ParseTuple(args, "OO:gram_pair", &left, &right)) return NULL;
    Py_buffer a, b;
    if (get_double_buffer(left, &a) < 0) return NULL;
    if (get_double_buffer(right, &b) < 0) {
        PyBuffer_Release(&a);
        return NULL;
    }
    if (a.len != b.len) {
        PyBuffer_Release(&a);
        PyBuffer_Release(&b);
        PyErr_SetString(PyExc_ValueError, "gram_pair requires equal lengths");
        return NULL;
    }
    double result[3] = {0.0, 0.0, 0.0};
    size_t n = (size_t)(a.len / sizeof(double));
    enum balansis_sum_status status;
    RUN_KERNEL(n, status, balansis_gram_pair(a.buf, b.buf, n, result));
    PyBuffer_Release(&a);
    PyBuffer_Release(&b);
    if (status != BALANSIS_SUM_OK) {
        PyErr_SetString(status == BALANSIS_SUM_NONFINITE ? PyExc_ValueError : PyExc_OverflowError,
            status == BALANSIS_SUM_NONFINITE ? "gram_pair requires finite values" :
            "rounded Gram entry overflowed float64");
        return NULL;
    }
    return Py_BuildValue("(ddd)", result[0], result[1], result[2]);
}

static PyObject *sum_sign(PyObject *self, PyObject *input)
{
    (void)self;
    Py_buffer view;
    if (get_double_buffer(input, &view) < 0) return NULL;
    size_t n = (size_t)view.len / sizeof(double);
    int sign = 0;
    enum balansis_sum_status status;
    RUN_KERNEL(n, status, balansis_sum_sign(view.buf, n, &sign));
    PyBuffer_Release(&view);
    if (status != BALANSIS_SUM_OK) return status_error(status, "sum_sign");
    return PyLong_FromLong(sign);
}

static PyObject *dot_sign(PyObject *self, PyObject *args)
{
    (void)self;
    PyObject *left, *right;
    if (!PyArg_ParseTuple(args, "OO:dot_sign", &left, &right)) return NULL;
    Py_buffer a, b;
    if (get_double_buffer(left, &a) < 0) return NULL;
    if (get_double_buffer(right, &b) < 0) {
        PyBuffer_Release(&a);
        return NULL;
    }
    if (a.len != b.len) {
        PyBuffer_Release(&a);
        PyBuffer_Release(&b);
        PyErr_SetString(PyExc_ValueError, "dot_sign requires equal lengths");
        return NULL;
    }
    size_t n = (size_t)a.len / sizeof(double);
    int sign = 0;
    enum balansis_sum_status status;
    RUN_KERNEL(n, status, balansis_dot_sign(a.buf, b.buf, n, &sign));
    PyBuffer_Release(&a);
    PyBuffer_Release(&b);
    if (status != BALANSIS_SUM_OK) return status_error(status, "dot_sign");
    return PyLong_FromLong(sign);
}

static PyMethodDef methods[] = {
    {"sum_sign", sum_sign, METH_O, "Sign of exact sum before rounding."},
    {"dot_sign", dot_sign, METH_VARARGS, "Sign of exact dot before rounding."},
    {"neumaier_sum", neumaier_sum, METH_O,
     "Return (sum, signed correction) for a contiguous native float64 buffer."},
    {"exact_dot", exact_dot, METH_VARARGS,
     "Exact dot product of finite binary64 buffers, rounded once to nearest-even."},
    {"exact_dot_v1", exact_dot_v1, METH_VARARGS,
     "Reference (v1) exact dot product; same contract as exact_dot."},
    {"exact_sum", exact_sum, METH_O,
     "Exact sum of a finite binary64 buffer, rounded once to nearest-even."},
    {"exact_sum_v1", exact_sum_v1, METH_O,
     "Reference (v1) exact sum; same contract as exact_sum."},
    {"gram_pair", gram_pair, METH_VARARGS,
     "Return exact (dot(a,a), dot(b,b), dot(a,b)) rounded to binary64."},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef module = {
    PyModuleDef_HEAD_INIT, "_balansis_kernels",
    "Strict binary64 sums and exact dot products. Backward-compatible kernel API 1.",
    -1, methods, NULL, NULL, NULL, NULL
};

PyMODINIT_FUNC PyInit__balansis_kernels(void)
{
    double one = 1.0;
    uint64_t bits;
    memcpy(&bits, &one, sizeof(bits));
    if (bits != UINT64_C(0x3ff0000000000000)) {
        PyErr_SetString(PyExc_ImportError, "IEEE-754 binary64 layout required");
        return NULL;
    }
    PyObject *m = PyModule_Create(&module);
    if (m == NULL) return NULL;
    if (PyModule_AddIntConstant(m, "API_VERSION", 1) < 0 ||
        PyModule_AddStringConstant(m, "EXACT_KERNEL", balansis_exact_kernel_name()) < 0 ||
        PyModule_AddStringConstant(m, "SOURCE_SHA256", BALANSIS_SOURCE_SHA256) < 0) {
        Py_DECREF(m);
        return NULL;
    }
    return m;
}
