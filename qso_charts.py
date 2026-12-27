from datetime import date, datetime, timedelta
import logging
import numpy as np
from matplotlib.dates import DateFormatter, YearLocator, MonthLocator, DayLocator, HourLocator, date2num

import matplotlib.pyplot as plt

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import shapely.geometry as sgeom

import adif

WIDTH_INCHES = 16
HEIGHT_INCHES = 9
FG = 'k'
BG = 'w'


class QsoChart:

    def __init__(self, title:str = 'untitled', filename:str|None = None, tight_layout=True):
        self.title = title
        self.filename = filename
        self.bin_data = None
        self.fig = None
        self.ax = None
        self.WIDTH_INCHES = 16
        self.HEIGHT_INCHES = 9
        self.FG = 'k'
        self.BG = 'w'

        if tight_layout:
            self.fig = plt.Figure(figsize=(self.WIDTH_INCHES, self.HEIGHT_INCHES), dpi=100, tight_layout=True)
        else:
            self.fig = plt.Figure(figsize=(self.WIDTH_INCHES, self.HEIGHT_INCHES), dpi=100)
        dts = datetime.now().strftime('%Y-%m-%d')
        self.fig.text(1.0, 0.0, dts, fontsize=12, color='black',
                      ha='right', va='bottom', transform=self.fig.transFigure)
        return

    def save_chart(self):
        if self.filename is not None:
            logging.info(f'writing image file {self.filename}')
            self.fig.savefig(self.filename, facecolor=BG)
        else:
            # Figures are created with a bare plt.Figure (not registered with
            # pyplot), so there is no figure manager to show them. A filename
            # is required for the chart to be saved or displayed.
            logging.warning(f'no filename for chart "{self.title}"; chart not saved')
        plt.close(self.fig)


class BinnedQSOData:
    def __init__(self, first_datetime, last_datetime):
        # bin labels are built with utcfromtimestamp(), so the input
        # datetimes must be timezone-aware (UTC); naive ones would silently
        # shift every bin by the local timezone offset.
        if first_datetime.tzinfo is None or last_datetime.tzinfo is None:
            raise ValueError(f'BinnedQSOData requires timezone-aware (UTC) datetimes, got {first_datetime!r} / {last_datetime!r}')
        self.offset = int(first_datetime.timestamp())
        days = (last_datetime - first_datetime)
        self.num_days = days.days + 1

        if self.num_days <= 7:  # a week
            self.bin_size = 1800  # 1/2 hour
            self.num_bins = self.num_days * 24 * 2 + 1
        elif self.num_days <= 28:  # a month
            self.bin_size = 3600 * 12  # 12 hours
            self.num_bins = self.num_days * 2 + 1
        elif self.num_days <= 365:  # 1 year
            self.bin_size = 86400  # 1 day
            self.num_bins = self.num_days + 1
        elif self.num_days <= 3653:  # 10 years
            self.bin_size = 86400 * 7  # 7 days
            self.num_bins = self.num_days // 7 + 1
        elif self.num_days <= 7305:  # 20 years
            self.bin_size = 86400 * 7  # 7 days
            self.num_bins = self.num_days // 7 + 1
        else:  # > 20 years
            self.bin_size = 86400 * 28  # 4 weeks
            self.num_bins = self.num_days // 28 + 1

        self.data = []
        for i in range(self.num_bins):
            ts = self.offset + i * self.bin_size
            dt = datetime.utcfromtimestamp(ts)
            self.data.append({'datetime': dt})
        logging.info(f'num_days = {self.num_days}')
        logging.info(f'num_bins = {self.num_bins}')
        logging.info(f'offset = {self.offset}')
        logging.info(f'bin_size = {self.bin_size}')

    def get_bin(self, data_datetime):
        ts = int(data_datetime.timestamp())
        ts = ts - self.offset
        bin_num = ts // self.bin_size
        return bin_num


class BinnedQSOChart(QsoChart):
    """
    base class for all time-binned QSO charts.
    note that plot_dates is instantiated at the class level;
    the assumption is that if more than one chart function is called,
    it will have the same date range as the last one, which will prevent
    repeated calls to matplotlib's date2num() function, which is slow-ish.
    """
    plot_dates = None
    plot_dates_start = None
    plot_dates_end = None

    def __init__(self, bin_data, title:str, filename:str|None = None,
                 start_date:date|None = None, end_date:date|None = None, max_y: int = 0):
        super().__init__(title, filename, True)
        self.bin_data = bin_data
        self.start_date = start_date
        self.end_date = end_date
        self.maxy = max_y

        if start_date is None:
            bins_start_date = self.bin_data.data[0].get('datetime')
            if bins_start_date is not None:
                start_date = bins_start_date.date()
        if end_date is None:
            bins_end_date = self.bin_data.data[-1].get('datetime')
            if bins_end_date is not None:
                end_date = bins_end_date.date() + timedelta(days=1)  # get one more day

        range_start_date = date2num(bin_data.data[0]['datetime'])
        range_end_date = date2num(bin_data.data[-1]['datetime'])

        if ((range_start_date != BinnedQSOChart.plot_dates_start) or
            (range_end_date != BinnedQSOChart.plot_dates_end) or
            (BinnedQSOChart.plot_dates is None)):
            BinnedQSOChart.plot_dates_start = range_start_date
            BinnedQSOChart.plot_dates_end = range_end_date
            BinnedQSOChart.plot_dates = date2num([bin_dict['datetime'] for bin_dict in bin_data.data])

        self.ax = self.fig.add_subplot(111, facecolor=self.BG)
        self.ax.set_title(self.title, color=self.FG, size='xx-large', weight='bold')

        self.ax.set_xlim(start_date, end_date)
        if max_y != 0:
            self.ax.set_ylim(0, max_y)
        self.ax.grid(True)

        self.ax.tick_params(axis='y', colors=FG, which='both', direction='out')
        self.ax.tick_params(axis='x', colors=FG, which='both', direction='out', top=False)
        self.ax.set_ylabel('QSOs', color=FG, size='x-large', weight='bold')

        self.ax.spines['left'].set_color(FG)
        self.ax.spines['right'].set_color(FG)
        self.ax.spines['top'].set_color(FG)
        self.ax.spines['bottom'].set_color(FG)

        if self.bin_data.num_days <= 31:  # month or less
            self.ax.xaxis.set_major_locator(DayLocator())
            self.ax.xaxis.set_minor_locator(HourLocator())
            self.ax.xaxis.set_major_formatter(DateFormatter('%m-%d'))
        elif bin_data.num_bins <= 366:  # a year or less
            self.ax.xaxis.set_major_locator(MonthLocator())
            self.ax.xaxis.set_major_formatter(DateFormatter('%b %y'))
        else:
            self.ax.xaxis.set_major_locator(YearLocator())
            self.ax.xaxis.set_minor_locator(MonthLocator())
            self.ax.xaxis.set_major_formatter(DateFormatter('%Y'))
        self.ax.set_xlabel('Date', color=FG, size='x-large', weight='bold')


class QSOsByDateChart(BinnedQSOChart):
    def __init__(self, bin_data, title:str, filename:str|None=None,
                 start_date:date|None = None, end_date:date|None = None):
        logging.info(f'drawing QSOsByDateChart "{title}" to {filename}.')
        # calculate some data before setting up the chart...
        last_bin = bin_data.data[-1]
        data = [
            [bin_dict['total_dxcc'] for bin_dict in bin_data.data],
            [bin_dict['total_challenge'] - bin_dict['total_dxcc'] for bin_dict in bin_data.data],
            [bin_dict['total_confirmed'] - bin_dict['total_challenge'] for bin_dict in bin_data.data],
            [bin_dict['total_worked'] - bin_dict['total_confirmed'] for bin_dict in bin_data.data]
        ]
        biggest = max(bin_dict['total_worked'] for bin_dict in bin_data.data)

        scale_factor = 1000
        upper = (biggest // scale_factor + 1) * scale_factor

        super().__init__(bin_data, title, filename, start_date, end_date, upper)

        plot_dates = BinnedQSOChart.plot_dates
        colors = ['#ffff00', '#ff9933', '#cc6600', '#660000']
        labels = [f"{last_bin['total_dxcc']} dxcc",
                 f"{last_bin['total_challenge']} challenge",
                 f"{last_bin['total_confirmed']} confirmed",
                 f"{last_bin['total_worked']} logged"]

        self.ax.stackplot(plot_dates, data[0], data[1], data[2], data[3], labels=labels, colors=colors, linewidth=0.2)

        self.ax.set_ylabel('QSOs', color=FG, size='x-large', weight='bold')

        legend = self.ax.legend(loc='upper left', facecolor=BG, edgecolor=FG)
        for text in legend.get_texts():
            text.set_color(FG)

        self.save_chart()


class DXCCQSOsChart(BinnedQSOChart):
    def __init__(self, bin_data, title, filename=None, start_date=None, end_date=None):
        logging.info(f'drawing DXCCQSOsChart "{title}" to {filename}.')
        # calculate some data before setting up the chart...
        total_dxcc_data = []
        total_challenge_data = []

        for bin_dict in bin_data.data:
            total_dxcc_data.append(bin_dict['total_dxcc'])
            total_challenge_data.append(bin_dict['total_challenge'])

        number_dxcc = bin_data.data[-1]['total_dxcc']
        number_challenge = bin_data.data[-1]['total_challenge']

        super().__init__(bin_data, title, filename, start_date, end_date, 0)
        plot_dates = BinnedQSOChart.plot_dates

        axb = self.ax.twinx()
        self.ax.set_ylim(0, 350)
        axb.set_ylim(0, 3500)

        lines1 = self.ax.plot(plot_dates, total_dxcc_data,
                                   color='red', linestyle='-',
                                   mew=0, markersize=5, label='Current DXCCs ({:d})'.format(number_dxcc))
        lines2 = axb.plot(plot_dates, total_challenge_data,
                               color='green', linestyle=':',
                               mew=0, markersize=5, label='Challenge ({:d})'.format(number_challenge))

        self.ax.set_ylabel('DXCCs', color='r', size='x-large', weight='bold')
        yticks = [0, 50, 100, 150, 200, 250, 300, 331, 340, 350]
        labels = ['0', '50', '100', '150', '200', '250', '300', 'Honor Roll', '340', '350']
        self.ax.set_yticks(yticks, labels)
        self.ax.tick_params(axis='y', colors=FG, which='major', direction='out', right=False, labelcolor='r')
        self.ax.tick_params(axis='x', colors=FG, which='both', direction='out', top=False)

        axb.set_ylabel('Challenge', color='g', size='x-large', weight='bold')
        challenge_ticks = [500, 1000, 1500, 2000, 2500, 3000, 3500]
        axb.set_yticks(challenge_ticks)
        axb.tick_params(axis='y', colors=FG, which='major', direction='out', left=False, labelcolor='g')
        axb.tick_params(axis='y', colors=FG, which='minor', direction='out', left=False, labelcolor='g', pad=-72)

        lines = lines1 + lines2
        labels = [str(line.get_label()) for line in lines]

        legend = self.ax.legend(lines, labels, loc='upper left', numpoints=1, facecolor=BG, edgecolor=FG)
        for text in legend.get_texts():
            text.set_color(FG)

        self.save_chart()


class VuccFfmaQSOsChart(BinnedQSOChart):
    def __init__(self, bin_data, title:str, filename:str|None = None,
                 start_date:date|None = None, end_date:date|None = None):
        logging.info(f'drawing VuccFfmaQSOsChart "{title}" to {filename}.')
        # calculate some data before setting up the chart...
        total_vucc_data = []
        total_ffma_data = []

        for bin_dict in bin_data.data:
            total_vucc_data.append(bin_dict['total_vucc'])
            total_ffma_data.append(bin_dict['total_ffma'])

        number_vucc = bin_data.data[-1]['total_vucc']
        number_ffma = bin_data.data[-1]['total_ffma']

        limit_factor = 500
        limit = (int(number_vucc / limit_factor) + 1) * limit_factor

        super().__init__(bin_data, title, filename, start_date, end_date, limit)
        plot_dates = BinnedQSOChart.plot_dates

        self.ax.set_ylim(0, limit)
        axb = self.ax.twinx()
        axb.set_ylim(0, 500)  # 488 FFMA grids

        lines1 = self.ax.plot(plot_dates, total_vucc_data,
                              color='red', linestyle='-',
                              mew=0, markersize=5, label='Confirmed VUCC QSOs ({:d})'.format(number_vucc))
        lines2 = axb.plot(plot_dates, total_ffma_data,
                          color='green', linestyle=':',
                          mew=0, markersize=5, label='Confirmed FFMA QSOs ({:d})'.format(number_ffma))

        self.ax.tick_params(axis='y', colors=FG, which='major', direction='out', right=False, labelcolor='r')
        step = 50 if limit < 1000 else 100
        yticks = [i for i in range(0, limit + 1, step)]
        self.ax.set_yticks(yticks)

        self.ax.set_ylabel('Confirmed VUCC QSOs', color='r', size='x-large', weight='bold')
        axb.set_ylabel('Confirmed FFMA QSOs', color='g', size='x-large', weight='bold')
        ffma_ticks = [0, 50, 100, 150, 200, 250, 300, 350, 400, 450, 488]
        ffma_tick_labels = ['0', '50', '100', '150', '200', '250', '300', '350', '400', '450', 'FFMA 488']
        axb.tick_params(axis='y', colors=FG, which='major', direction='out', left=False, labelcolor='g')
        axb.set_yticks(ffma_ticks, ffma_tick_labels)
        axb.tick_params(axis='y', colors=FG, which='minor', direction='out', left=False, labelcolor='g', pad=-72)

        lines = lines1 + lines2
        labels = [str(line.get_label()) for line in lines]

        legend = self.ax.legend(lines, labels, loc='upper left', numpoints=1, facecolor=BG, edgecolor=FG)
        for text in legend.get_texts():
            text.set_color(FG)

        self.save_chart()


class ChallengeBandsByDateChart(BinnedQSOChart):
    def __init__(self, bin_data, title:str, filename:str|None =None,
                 start_date:date|None = None, end_date:date|None = None):
        logging.info(f'drawing ChallengeBandsByDateChart "{title}" to {filename}.')
        # calculate some data before setting up the chart...
        challenge_bands = ['160M', '80M', '40M', '30M', '20M', '17M', '15M', '12M', '10M', '6M']
        colors = ['r', 'g', 'b', 'c', 'r', '#990099', '#ff6600', '#00ff00', '#663300', '#00ff99']
        line_styles = [':', '--', '--', '-', '--', ':', '--', ':', '--', '--']

        data = [[], [], [], [], [], [], [], [], [], [], []]
        totals = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]

        biggest = 0
        for bin_dict in bin_data.data:
            bin_date = bin_dict['datetime']
            data[0].append(bin_date)
            for i in range(0, len(challenge_bands)):
                totals[i] += bin_dict['challenge_' + challenge_bands[i]]
                if totals[i] > biggest:
                    biggest = totals[i]
                data[i + 1].append(totals[i])

        scale_factor = 50
        y_end = (int(biggest / scale_factor) + 1) * scale_factor

        super().__init__(bin_data, title, filename, start_date, end_date, 0)
        plot_dates = BinnedQSOChart.plot_dates

        self.ax.set_ylim(0, y_end)

        step = 50 if y_end < 1000 else 100
        yticks = [i for i in range(0, y_end + 1, step)]
        self.ax.set_yticks(yticks)

        for i in range(0, len(challenge_bands)):
            self.ax.plot(plot_dates, data[i + 1],
                         color=colors[i],
                         linestyle=line_styles[i],
                         mew=0, markersize=5, label='{:s} ({:d})'.format(challenge_bands[i], totals[i]))

        legend = self.ax.legend(loc='upper left', numpoints=1, facecolor=BG, edgecolor=FG)
        for text in legend.get_texts():
            text.set_color(FG)

        self.save_chart()


# Bar charts draw one artist per bin; beyond this many bins the bars are
# sub-pixel on a 16-inch figure, so consecutive bins get aggregated instead.
MAX_BAR_CHART_BINS = 500


def coarsen_bins(plot_dates, series, max_bins=MAX_BAR_CHART_BINS):
    """Aggregate consecutive bins until at most max_bins remain.

    plot_dates: one date per bin, contiguous
    series: dict of name -> per-bin values
    returns (plot_dates, {name: np.ndarray}) with the same keys
    """
    n = len(plot_dates)
    if n == 0:
        return plot_dates, {name: np.asarray(values) for name, values in series.items()}
    factor = max(1, -(-n // max_bins))  # smallest factor keeping <= max_bins
    n_new = (n + factor - 1) // factor
    new_dates = plot_dates[::factor]
    out = {}
    for name, values in series.items():
        a = np.asarray(values, dtype=np.int64)
        padded = np.zeros(n_new * factor, dtype=np.int64)
        padded[:n] = a
        out[name] = padded.reshape(n_new, factor).sum(axis=1)
    return new_dates, out


def bin_width_days(plot_dates, base_bin_days=1.0):
    """Bar width of one (possibly coarsened) bin, in days.

    Consecutive bins may be a week apart (weekly bins) or several weeks
    apart after coarsening, so the median gap between consecutive dates
    is the true bin pitch. Bars are drawn slightly narrower than the pitch
    so adjacent bars never touch or overlap.
    """
    if len(plot_dates) < 2:
        return base_bin_days * 0.9
    diffs = np.diff(np.asarray(plot_dates).astype('datetime64[D]').astype(np.int64))
    diffs = diffs[diffs > 0]
    if len(diffs) == 0:
        return base_bin_days * 0.9
    return float(np.median(diffs)) * 0.9


class QSOsRateChart(BinnedQSOChart):
    def __init__(self, bin_data, title:str, filename:str|None = None,
                 start_date:date|None = None, end_date:date|None = None):
        logging.info(f'drawing QSOsRateChart "{title}" to {filename}.')
        # calculate some data before setting up the chart...
        # Filter data first
        filtered = [
            bin_dict
            for bin_dict in bin_data.data
            if (start_date is None or bin_dict['datetime'].date() >= start_date)
            and (end_date is None or bin_dict['datetime'].date() <= end_date)
        ]
        plot_dates = [np.datetime64(bin_dict['datetime'].date()) for bin_dict in filtered]
        series = {
            'new_dxcc': [bin_dict['new_dxcc'] for bin_dict in filtered],
            'challenge': [bin_dict['challenge'] - bin_dict['new_dxcc'] for bin_dict in filtered],
            'confirmed': [bin_dict['confirmed'] - bin_dict['challenge'] for bin_dict in filtered],
            'worked': [bin_dict['worked'] - bin_dict['confirmed'] for bin_dict in filtered]
        }
        plot_dates, series = coarsen_bins(plot_dates, series)

        super().__init__(bin_data, title, filename, start_date, end_date, 0)

        colors = ['#ff3333', '#cccc00', '#009900', '#000099']
        labels = ['DXCC Entity', 'Challenge', 'Confirmed', 'Logged']
        # stacked bars: one ax.bar (single Rectangle collection) per series,
        # each bar centered on its bin's date.
        width = np.timedelta64(max(1, int(round(bin_width_days(plot_dates)))), 'D')
        offset = np.zeros(len(plot_dates))
        for key, color, label in zip(('new_dxcc', 'challenge', 'confirmed', 'worked'), colors, labels):
            values = series[key]
            self.ax.bar(plot_dates, values, bottom=offset, width=width,
                        color=color, label=label)
            offset += values

        legend = self.ax.legend(loc='upper left', numpoints=1, facecolor=BG, edgecolor=FG)
        for text in legend.get_texts():
            text.set_color(FG)
        self.save_chart()


class QSOsByBandRateChart(BinnedQSOChart):
    def __init__(self, bin_data, title, filename=None, start_date=None, end_date=None):
        logging.info(f'drawing QSOsByBandRateChart "{title}" to {filename}.')
        # calculate some data before setting up the chart...
        challenge_bands = ['160M', '80M', '40M', '30M', '20M', '17M', '15M', '12M', '10M', '6M']
        colors = ['violet', 'g', 'b', 'c', 'r', '#ffff00', '#ff6600', '#00ff00', '#663300', '#00ffff']

        filtered = [
            bin_dict
            for bin_dict in bin_data.data
            if (start_date is None or bin_dict['datetime'].date() >= start_date)
            and (end_date is None or bin_dict['datetime'].date() <= end_date)
        ]
        plot_dates = [np.datetime64(bin_dict['datetime'].date()) for bin_dict in filtered]
        series = {band: [bin_dict[band] for bin_dict in filtered] for band in challenge_bands}
        plot_dates, series = coarsen_bins(plot_dates, series)

        if plot_dates:
            totals = np.zeros(len(plot_dates))
            for values in series.values():
                totals += values
            maxy = int(totals.max())
        else:
            maxy = 0

        super().__init__(bin_data, title, filename, start_date, end_date, maxy)

        # stacked bars: one ax.bar (single Rectangle collection) per band,
        # each bar centered on its bin's date.
        width = np.timedelta64(max(1, int(round(bin_width_days(plot_dates)))), 'D')
        offset = np.zeros(len(plot_dates))
        for i in range(0, len(challenge_bands)):
            values = series[challenge_bands[i]]
            self.ax.bar(plot_dates, values, bottom=offset, width=width,
                        color=colors[i], label=challenge_bands[i])
            offset += values

        legend = self.ax.legend(loc='upper left', numpoints=1, facecolor=BG, edgecolor=FG)
        for text in legend.get_texts():
            text.set_color(FG)

        self.save_chart()


class QSOsByLotwModeGroupRateChart(BinnedQSOChart):
    def __init__(self, bin_data, title:str, filename:str|None = None,
                 start_date:date|None = None, end_date:date|None = None):
        logging.info(f'drawing QSOsByAdifModeRateChart "{title}" to {filename}.')
        # calculate some data before setting up the chart...
        colors = ['r', 'g', 'c', 'b']
        filtered = [
            bin_dict
            for bin_dict in bin_data.data
            if (start_date is None or bin_dict['datetime'].date() >= start_date)
            and (end_date is None or bin_dict['datetime'].date() <= end_date)
        ]

        modes_count : dict[str, int] = {}
        for mode in adif.LOTW_MODE_GROUPS:
            modes_count[mode] = 0

        for bin_dict in filtered:
            for mode in adif.LOTW_MODE_GROUPS:
                modes_count[mode] += bin_dict[mode]

        for mode in adif.LOTW_MODE_GROUPS:
            if modes_count[mode] == 0:
                del modes_count[mode]

        filtered_modes = sorted(modes_count, key=modes_count.get, reverse=True)

        plot_dates = [np.datetime64(bin_dict['datetime'].date()) for bin_dict in filtered]
        series = {mode: [bin_dict[mode] for bin_dict in filtered] for mode in filtered_modes}
        plot_dates, series = coarsen_bins(plot_dates, series)

        if plot_dates:
            totals = np.zeros(len(plot_dates))
            for values in series.values():
                totals += values
            maxy = int(totals.max())
        else:
            maxy = 0

        super().__init__(bin_data, title, filename, start_date, end_date, maxy)

        # stacked bars: one ax.bar (single Rectangle collection) per mode,
        # each bar centered on its bin's date.
        width = np.timedelta64(max(1, int(round(bin_width_days(plot_dates)))), 'D')
        offset = np.zeros(len(plot_dates))
        for i in range(0, len(filtered_modes)):
            values = series[filtered_modes[i]]
            self.ax.bar(plot_dates, values, bottom=offset, width=width,
                        color=colors[i], label=filtered_modes[i])
            offset += values

        legend = self.ax.legend(loc='upper left', numpoints=1, facecolor=BG, edgecolor=FG)
        for text in legend.get_texts():
            text.set_color(FG)

        self.save_chart()


class QSOsByQSOModeRateChart(BinnedQSOChart):
    def __init__(self, bin_data, title:str, filename:str|None = None,
                 start_date:date|None = None, end_date:date|None = None):
        logging.info(f'drawing QSOsByQSOModeRateChart "{title}" to {filename}.')
        colors = [
            "#1f77b4",  # Muted Blue
            "#ff7f0e",  # Safety Orange
            "#2ca02c",  # Cooked Asparagus Green
            "#d62728",  # Brick Red
            "#9467bd",  # Muted Purple
            "#8c564b",  # Chestnut Brown
            "#e377c2",  # Raspberry Yogurt Pink
            "#7f7f7f",  # Middle Gray
            "#bcbd22",  # Curry Yellow-Green
            "#17becf",  # Blue-Teal
            "#000080",  # Navy
            "#ff1493",  # Deep Pink
            "#008080",  # Dark Teal
            "#ffd700",  # Gold
            "#4b0082",  # Indigo
            "#ff6347",  # Tomato
        ]

        # calculate some data before setting up the chart...
        filtered = [
            bin_dict
            for bin_dict in bin_data.data
            if (start_date is None or bin_dict['datetime'].date() >= start_date)
            and (end_date is None or bin_dict['datetime'].date() <= end_date)
        ]

        modes_count = {}
        for mode in adif.QSO_MODES:
            modes_count[mode] = 0

        for bin_dict in filtered:
            for mode in adif.QSO_MODES:
                modes_count[mode] += bin_dict['qso_mode_' + mode]

        for mode in adif.QSO_MODES:
            if modes_count[mode] == 0:
                del modes_count[mode]

        filtered_modes = sorted(modes_count, key=modes_count.get, reverse=True)

        plot_dates = [np.datetime64(bin_dict['datetime'].date()) for bin_dict in filtered]
        series = {mode: [bin_dict['qso_mode_' + mode] for bin_dict in filtered] for mode in filtered_modes}
        plot_dates, series = coarsen_bins(plot_dates, series)

        if plot_dates:
            totals = np.zeros(len(plot_dates))
            for values in series.values():
                totals += values
            maxy = int(totals.max())
        else:
            maxy = 0

        super().__init__(bin_data, title, filename, start_date, end_date, maxy)

        # stacked bars: one ax.bar (single Rectangle collection) per mode,
        # each bar centered on its bin's date.
        width = np.timedelta64(max(1, int(round(bin_width_days(plot_dates)))), 'D')
        offset = np.zeros(len(plot_dates))
        for i in range(0, len(filtered_modes)):
            values = series[filtered_modes[i]]
            self.ax.bar(plot_dates, values, bottom=offset, width=width,
                        color=colors[i], label=filtered_modes[i])
            offset += values

        legend = self.ax.legend(loc='upper left', numpoints=1, facecolor=BG, edgecolor=FG)
        for text in legend.get_texts():
            text.set_color(FG)
        self.save_chart()


def grid_square_box(grid):
    grid = grid.upper()
    ord_A = ord('A')
    ord_0 = ord('0')
    lon = (ord(grid[0]) - ord_A) * 20
    lon += (ord(grid[2]) - ord_0) * 2
    lat = (ord(grid[1]) - ord_A) * 10
    lat += (ord(grid[3]) - ord_0)
    lon -= 180
    lat -= 90
    return sgeom.box(lon, lat, lon + 2, lat + 1)


class QSOsMap(QsoChart):
    def __init__(self, qsos, title:str, filename:str|None=None,
                 start_date:date|None = None, end_date:date|None = None, confirmed_only : bool = True):
        logging.info(f'drawing QSOsMap "{title}" to {filename}.')
        super().__init__(title, filename, tight_layout=False)
        grids = {}
        most = 0
        unconfirmed_with_grid = 0
        for qso in qsos:
            if start_date is not None or end_date is not None:
                qso_timestamp = qso.get('app_lotw_qso_timestamp')
                if isinstance(qso_timestamp, datetime):
                    qso_date = qso_timestamp.date()
                else:
                    qso_date_string = qso.get('qso_date')
                    if qso_date_string is None:
                        continue
                    qso_date = datetime.date(int(qso_date_string[0:4]), int(qso_date_string[4:6]), int(qso_date_string[6:8]))
                # end_date is inclusive, consistent with the other charts.
                if (start_date is not None and qso_date < start_date) or \
                        (end_date is not None and qso_date > end_date):
                    continue
            qsl_received = (qso.get('qsl_rcvd') or 'N').lower()
            # consistent with crunch_data: only explicit 'y' counts as confirmed.
            if not confirmed_only or qsl_received == 'y':
                grid = qso.get('gridsquare')
                if grid is not None:
                    if qsl_received != 'y':
                        unconfirmed_with_grid += 1
                    grid = grid[0:4].upper()
                    if grid not in grids:
                        grids[grid] = 0
                    grids[grid] += 1
                    if grids[grid] > most:
                        most = grids[grid]
        if unconfirmed_with_grid:
            logging.info(f'{unconfirmed_with_grid} QSOs have grids but are not confirmed.')

        projection = ccrs.PlateCarree(central_longitude=-110)
        # noinspection PyTypeChecker
        ax = self.fig.add_axes((0, 0, 1, 1), projection=projection)
        ax.set_title(title, color=self.FG, size='xx-large', weight='bold')

        # ax.stock_img()
        ax.add_feature(cfeature.LAND, color='white')
        ax.add_feature(cfeature.OCEAN, color='#afdfef')
        ax.add_feature(cfeature.LAKES, color='#afdfef')
        ax.add_feature(cfeature.COASTLINE, linewidth=0.5)
        ax.add_feature(cfeature.BORDERS, linewidth=0.5)

        # geographic lines: add international date line, equator, etc.
        map_lines = cfeature.NaturalEarthFeature(
            category='physical',
            name='geographic_lines',
            scale='110m',
            facecolor='none',
            edgecolor='black',
            linewidth=0.5
        )
        ax.add_feature(map_lines)

        color_palette = ['#0b0089', '#4100a0', '#6500aa', '#8500aa', '#a4109c', '#c03486',
                         '#cf4875', '#e3615f', '#f28047', '#fb9b30', '#ffb804', '#fbdc00', '#f0fb00',
                         ]
        num_colors = len(color_palette)
        scale = most / num_colors
        scale = max(scale, 1)

        # batch grid boxes by palette color so add_geometries is called once per color.
        grid_boxes = {}
        for grid in grids.keys():
            if len(grid) >= 4:
                count = grids[grid]
                index = min(int(count / scale), num_colors - 1)
                grid_boxes.setdefault(index, []).append(grid_square_box(grid))
        for index in sorted(grid_boxes):
            clr = color_palette[index]
            ax.add_geometries(grid_boxes[index], ccrs.PlateCarree(), alpha=0.5, facecolor=clr, edgecolor=clr, linewidth=0)

        self.save_chart()
