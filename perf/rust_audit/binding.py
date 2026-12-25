"""Minimal strided ctypes binding for the research-only Rust kernel."""

import ctypes as ct

import numpy as np


class Matrix(ct.Structure):
    _fields_ = [("ptr", ct.c_void_p), ("row_stride", ct.c_size_t), ("col_stride", ct.c_size_t)]

    @classmethod
    def from_array(cls, matrix, dtype, shape):
        if matrix.shape != shape or matrix.dtype != np.dtype(dtype) or min(matrix.strides) < 0:
            raise ValueError("Unexpected matrix type, shape or stride")
        return cls(matrix.ctypes.data, *matrix.strides)


def vector(source, dtype):
    if source.ndim != 1 or source.dtype.kind not in "iuf":
        raise ValueError("Expected a numeric vector")
    return np.require(source, dtype=dtype, requirements=["C", "A"])


class RustTrailing:
    def __init__(self, library):
        self.library = ct.CDLL(str(library))
        self.scan = self.library.trailing
        self.scan.argtypes = [Matrix] * 4 + [ct.c_void_p] * 4 + [ct.c_size_t] * 2 + [ct.c_void_p] * 2
        self.scan.restype = None

    def __call__(self, close, open_, next_open, locked, benchmark, days, codes, kinds):
        shape = close.shape
        if len(shape) != 2 or not all(shape):
            raise ValueError("Expected a nonempty price matrix")
        matrices = [Matrix.from_array(price, np.float64, shape) for price in (close, open_, next_open)]
        matrices.append(Matrix.from_array(locked, np.bool_, shape))
        benchmark = vector(benchmark, np.float64)
        if any(index.dtype.kind not in "iu" or index.ndim != 1
               for index in (days, codes, kinds)):
            raise ValueError("Expected integer event vectors")
        if (len(benchmark) != shape[0] or not len(days) == len(codes) == len(kinds)
                or np.any(days < 0) or np.any(days >= shape[0])
                or np.any(codes < 0) or np.any(codes >= shape[1])
                or np.any((kinds < 0) | (kinds > 2))):
            raise ValueError("Invalid benchmark or event vectors")
        days, codes, kinds = vector(days, np.int64), vector(codes, np.int64), vector(kinds, np.uint8)
        stock_return = np.empty(len(days), dtype=np.float64)
        benchmark_return = np.empty_like(stock_return)
        self.scan(*matrices, benchmark.ctypes.data, days.ctypes.data, codes.ctypes.data,
                  kinds.ctypes.data, shape[0], len(days), stock_return.ctypes.data, benchmark_return.ctypes.data)
        return stock_return, benchmark_return
