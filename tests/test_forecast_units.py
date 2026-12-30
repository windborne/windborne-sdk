"""WM-7 can return either preview or native units for the same forecast time."""
import csv
import json
from unittest.mock import patch

import pytest

from windborne import forecasts_api as api


@pytest.mark.parametrize('points', [api.get_point_forecasts, api.get_point_forecasts_interpolated])
@pytest.mark.parametrize('model', ['wm-7', 'wm7', 'WeatherMesh7', 'weathermesh-7'])
@pytest.mark.parametrize('temperature,pressure,temp_unit,pressure_unit', [
    (-3.0, 1013.25, '°C', 'hPa'),
    (270.15, 101325, 'K', 'Pa'),
])
def test_point_labels_follow_the_payload(points, model, temperature, pressure, temp_unit, pressure_unit,
                                         capsys, tmp_path):
    row = {'time': '2026-01-20T12:00:00Z', 'temperature_2m': temperature, 'pressure_msl': pressure}
    response = {'forecasts': [[row]]}
    output = tmp_path / 'points.json'
    with patch.object(api, 'make_api_request', return_value=response):
        result = points('40,-74', model=model, print_response=True, output_file=str(output))

    printed = capsys.readouterr().out
    assert f'2m Temperature ({temp_unit})' in printed
    assert f'2m Dewpoint ({temp_unit})' in printed
    assert f'MSL Pressure ({pressure_unit})' in printed
    assert str(temperature) in printed and str(pressure) in printed
    assert result is response
    assert result == json.loads(output.read_text())
    assert row['temperature_2m'] == temperature and row['pressure_msl'] == pressure


@pytest.mark.parametrize('sample,expected', [
    ({'temperature_2m': 0}, '2m Temperature (°C)'),
    ({'temperature_2m': 282.5}, '2m Temperature (K)'),
    ({'dewpoint_2m': 268.4}, '2m Dewpoint (K)'),
    ({'pressure_msl': 998.2}, 'MSL Pressure (hPa)'),
    ({'pressure_msl': 99820}, 'MSL Pressure (Pa)'),
])
def test_wm7_station_labels_skip_empty_groups_and_null_fields(sample, expected, capsys):
    missing = {'temperature_2m': None, 'dewpoint_2m': None, 'pressure_msl': None}
    response = {'forecasts': [[], [missing, sample]]}
    with patch.object(api, 'make_api_request', return_value=response):
        api.get_point_forecasts(stations='PANC;KJFK', model='wm-7', print_response=True)
    assert expected in capsys.readouterr().out


def test_missing_surface_values_only_omit_wm7_unit_labels(capsys):
    row = {'temperature_2m': None, 'temperature_500': 248, 'distribution': {'std': 2.3}}
    with patch.object(api, 'make_api_request', return_value={'forecasts': [[row]]}):
        api.get_point_forecasts_interpolated('40,-74', model='wm-7', print_response=True)
        printed = capsys.readouterr().out
        assert '2m Temperature' in printed and '2m Temperature (' not in printed
        assert 'MSL Pressure' in printed and 'MSL Pressure (' not in printed

        api.get_point_forecasts_interpolated('40,-74', model='wm', print_response=True)
        printed = capsys.readouterr().out
        assert '2m Temperature (°C)' in printed and 'MSL Pressure (hPa)' in printed


@pytest.mark.parametrize('suffix,unit,temperature,dewpoint', [
    ('c', '°C', -3.5, -5.5),
    ('k', 'K', 269.65, 267.65),
])
def test_sounding_labels_follow_field_names_and_preserve_csv(suffix, unit, temperature, dewpoint,
                                                             capsys, tmp_path):
    level = {'pressure_hpa': 850, f'temperature_{suffix}': temperature, f'dewpoint_{suffix}': dewpoint}
    response = {'data': [{'pressure_hpa': 1000}, level]}
    output = tmp_path / 'sounding.csv'
    with patch.object(api, 'make_api_request', return_value=response):
        result = api.get_interpolated_sounding('40,-74', model='wm-7', time='2026-01-20T12:00:00Z',
                                               print_response=True, output_file=str(output))
    printed = capsys.readouterr().out
    assert 'Pressure (hPa)' in printed
    assert f'Temp ({unit})' in printed and f'Dewpoint ({unit})' in printed
    assert str(temperature) in printed and str(dewpoint) in printed
    assert result is response
    with output.open(newline='') as file:
        assert list(csv.DictReader(file))[1] == {key: str(value) for key, value in level.items()}
