#[repr(C)]
pub struct Matrix {
    ptr: *const u8,
    row_stride: usize,
    col_stride: usize,
}

impl Matrix {
    unsafe fn get<T: Copy>(&self, row: usize, col: usize) -> T {
        self.ptr
            .add(row * self.row_stride + col * self.col_stride)
            .cast::<T>()
            .read_unaligned()
    }
}

/// The binding owns all arrays during the call and validates types, dimensions,
/// strides, indices, and writable nonoverlapping output buffers.
#[no_mangle]
pub unsafe extern "C" fn trailing(
    close: Matrix,
    open: Matrix,
    next_open: Matrix,
    locked: Matrix,
    benchmark: *const f64,
    event_days: *const i64,
    event_codes: *const i64,
    kinds: *const u8,
    days: usize,
    events: usize,
    stock_return: *mut f64,
    benchmark_return: *mut f64,
) {
    for event in 0..events {
        *stock_return.add(event) = f64::NAN;
        *benchmark_return.add(event) = f64::NAN;
        let kind = *kinds.add(event);
        if kind == 0 {
            continue;
        }
        let day = *event_days.add(event) as usize;
        let code = *event_codes.add(event) as usize;
        let horizon = if kind == 1 { 20 } else { 60 };
        let final_day = day + horizon;
        let entry = next_open.get::<f64>(day, code);
        if !(entry > 0.0) || locked.get::<u8>(day, code) != 0 || final_day + 1 >= days {
            continue;
        }
        let mut peak = f64::NEG_INFINITY;
        let mut first_hit = None;
        let mut missing = false;
        for date in day + 1..=final_day {
            let price = close.get::<f64>(date, code);
            if price.is_nan() {
                missing = true;
                break;
            }
            if price > peak {
                peak = price;
            }
            if first_hit.is_none() && price <= 0.9 * peak {
                first_hit = Some(date);
            }
        }
        if missing {
            continue;
        }
        let (exit, mark) = match first_hit {
            Some(hit) if hit < final_day => {
                let next = open.get::<f64>(hit + 1, code);
                let exit = if next > 0.0 { next } else { close.get::<f64>(hit + 1, code) };
                (exit, hit)
            }
            _ => (close.get::<f64>(final_day, code), final_day),
        };
        *stock_return.add(event) = (exit / entry - 1.0) * 100.0;
        *benchmark_return.add(event) = (*benchmark.add(mark) / *benchmark.add(day) - 1.0) * 100.0;
    }
}
