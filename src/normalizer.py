# Преобразование давления в МПа
def normalize_pressure(value, unit):
    if value is None:
        return None

    if unit == "MPa":
        return value
    elif unit == "bar":
        return round(value / 10, 4)
    elif unit == "kPa":
        return round(value / 1000, 4)

    raise ValueError(f"Неизвестная единица давления: {unit}")


# Преобразование дебита в м3/сут
def normalize_flow(value, unit):
    if value is None:
        return None

    if unit == "m3/day":
        return value
    elif unit == "l/day":
        return round(value / 1000, 4)

    raise ValueError(f"Неизвестная единица дебита: {unit}")


# Преобразование температуры в градусы Цельсия
def normalize_temperature(value, unit):
    if value is None:
        return None

    if unit == "C":
        return value
    elif unit == "F":
        return round((value - 32) * 5 / 9, 4)
    elif unit == "K":
        return round(value - 273.15, 4)

    raise ValueError(f"Неизвестная единица температуры: {unit}")
