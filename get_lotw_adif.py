#!/usr/bin/env python3
"""
Get ADIF data files from LoTW.

Functionality factored out of the adif-log-analyzer,
it is not appropriate for that application to fetch data,
only to analyze it.
"""

__author__ = 'Jeffrey B. Otterson, N1KDO'
__copyright__ = 'Copyright 2020, 2021, 2023, 2026 Jeffrey B. Otterson'
__license__ = 'Simplified BSD'
__version__ = '0.07'

import argparse
import logging
import os.path
import time
from datetime import date, datetime


import adif
import adif_log_analyzer
from adif_log_analyzer import convert_qso_date


def get_file_date_size(filename):
    if os.path.exists(filename):
        file_timestamp = os.path.getmtime(filename)
        file_size = os.path.getsize(filename)
        return file_timestamp, file_size
    else:
        return None, None


def show_file_info(filename):
    file_timestamp, file_size = get_file_date_size(filename)
    if file_timestamp is None:
        print('{} does not exist.'.format(filename))
    else:
        print('{} created {}, {} bytes'.format(filename, time.ctime(file_timestamp), file_size))


def menu():
    valid_choices = '01234567'
    while True:
        print('1. Download complete LoTW ADIF')
        print('2. Download updates to existing LoTW ADIF')
        print('3. Download DXCC QSL cards ADIF')
        print('4. Save current LoTW ADIF')
        print('5. Merge LoTW and DXCC QSLs into combined ADIF')
        print('6. Draw the charts from this data')
        print('7. Draw the charts from this data for a date range')
        print('0. Exit this program')
        print()
        choice = input('Your Choice? ')
        if len(choice) == 1 and choice in valid_choices:
            return choice
        print('bad choice.')


def get_password(password):
    if password is not None and len(password) >= 6:
        return password
    while True:
        password = input('Enter your LoTW Password: ')
        if password is not None and len(password) >= 6:
            return password


def get_date(prompt:str, default:date|None=None):
    date_str = input(f'{prompt} (YYYY-MM-DD) [default: {default}]: ')
    if date_str == '':
        return default
    try:
        return datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        print('invalid date format')
        return get_date(prompt, default)


def main():
    parser = argparse.ArgumentParser(description='get LoTW Records and plot')
    parser.add_argument('--debug', action='store_true', help='show logging informational output')
    parser.add_argument('--info', action='store_true', help='show informational diagnostic output')
    parser.add_argument('--login-callsign', type=str, help='Callsign to use to log in to LoTW')
    parser.add_argument('--password', type=str, help='Password to use to log into to LoTW')
    parser.add_argument('--callsign', type=str, help='Callsign to analyze records for')
    args = parser.parse_args()

    log_format = '%(asctime)s.%(msecs)03d %(levelname)-8s %(message)s'
    log_date_format = '%Y-%m-%d %H:%M:%S'
    if args.debug:
        logging.basicConfig(format=log_format, datefmt=log_date_format, level=logging.DEBUG)
    elif args.info:
        logging.basicConfig(format=log_format, datefmt=log_date_format, level=logging.INFO)
    else:
        logging.basicConfig(format=log_format, datefmt=log_date_format, level=logging.WARNING)

    logging.Formatter.converter = time.gmtime

    login_callsign = ''
    callsign = ''
    password = None

    if args.callsign is not None:
        callsign = args.callsign
        if args.login_callsign is None:
            login_callsign = args.callsign
    if args.login_callsign is not None:
        login_callsign = args.login_callsign

    if args.password is not None:
        password = args.password

    data_dir = 'data/'
    if not os.path.isdir(data_dir):
        print(f'cannot find data directory {data_dir}, creating...')
        os.mkdir(data_dir)

    if not os.path.isdir(adif_log_analyzer.charts_dir):
        print(f'cannot find data directory {adif_log_analyzer.charts_dir}, creating...')
        os.mkdir(adif_log_analyzer.charts_dir)

    while len(login_callsign) < 3:
        login_callsign = input('Please enter your lotw login callsign: ')

    while len(callsign) < 3:
        callsign = input(f'Please enter your callsign ({login_callsign}): ')
        if callsign == '':
            callsign = login_callsign

    filename_callsign = callsign.replace('/', '-')

    lotw_adif_file_name = '{}{}-lotw.adif'.format(data_dir, filename_callsign)
    lotw_adif_new_qsos_file_name = '{}{}-lotw-new-qsos.adif'.format(data_dir, filename_callsign)
    lotw_adif_new_qsls_file_name = '{}{}-lotw-new-qsls.adif'.format(data_dir, filename_callsign)
    dxcc_qsls_file_name = '{}{}-cards.adif'.format(data_dir, filename_callsign)

    if os.path.exists(lotw_adif_file_name):
        lotw_header, lotw_qsos = adif.read_adif_file(lotw_adif_file_name)
        if lotw_header.get('app_lotw_lastqsl') is None:
            lotw_header['app_lotw_lastqsl'] = lotw_header.get('app_lotw_lastqsorx')
    else:
        lotw_header = None
        lotw_qsos = None

    if os.path.exists(dxcc_qsls_file_name):
        dxcc_qsls_header, dxcc_qsl_cards = adif.read_adif_file(dxcc_qsls_file_name)
    else:
        dxcc_qsls_header = None
        dxcc_qsl_cards = None

    last_qso_date = None
    last_qsl_date = None
    unsaved_changes = False  # set by options 2/5, cleared by a successful save (4) or full download (1)

    while True:
        print('---------------------------------------')
        show_file_info(lotw_adif_file_name)
        if lotw_header is not None:
            print(f'{len(lotw_qsos)} QSOs')
            last_qso_date = lotw_header.get('app_lotw_lastqsorx')
            if last_qso_date is not None:
                print('Last QSO Received {}'.format(last_qso_date))
            last_qsl_date = lotw_header.get('app_lotw_lastqsl')
            if last_qsl_date is not None:
                print('Last QSL Received {}'.format(last_qsl_date))
        print('---------------------------------------')
        show_file_info(dxcc_qsls_file_name)
        if dxcc_qsls_header is not None:
            dxcc_record_updated = dxcc_qsls_header.get('app_lotw_dxccrecord_updated')
            if dxcc_record_updated is not None:
                print('DXCC Record Updated {}'.format(dxcc_record_updated))
            #  print(dxcc_qsls_header)
            print(f'{len(dxcc_qsl_cards)} DXCC QSL Cards')
        print('---------------------------------------')
        first_date = convert_qso_date(lotw_qsos[0]['qso_date'])
        last_date = convert_qso_date(lotw_qsos[-1]['qso_date'])
        print(f'first date: {first_date}')
        print(f'last date: {last_date}')
        choice = menu()
        if choice == '0':
            if unsaved_changes:
                print('WARNING: you have unsaved in-memory changes from option 2 (update) and/or option 5 (combine cards).')
                print('         They are NOT on disk; choose option 4 (Save) before exiting to keep them.')
                confirm = input('Exit anyway and abandon these changes? (y/N) ')
                if confirm.strip().lower() not in ('y', 'yes'):
                    continue
            exit()
        elif choice == '1':
            password = get_password(password)
            new_lotw_header, new_lotw_qsos = adif.get_lotw_adif(login_callsign, password, callsign, filename=lotw_adif_file_name)
            if new_lotw_qsos is None:
                logging.error('failed to download LoTW ADIF; in-memory data unchanged')
            else:
                lotw_header, lotw_qsos = new_lotw_header, new_lotw_qsos
                unsaved_changes = False  # full download was written to disk by the fetch
        elif choice == '2':
            if last_qso_date is None:
                print('Cannot update, no base, download first.')
            else:
                password = get_password(password)
                # LoTW expects YYYY-MM-DD; header values are 'YYYY-MM-DD HH:MM:SS'.
                qso_since = last_qso_date[:10]
                qsl_since = (last_qsl_date or '')[:10]
                logging.info(f'fetching new QSOs since {qso_since}')
                try:
                    new_lotw_qsos_header, new_lotw_qsos = adif.get_lotw_adif(login_callsign,
                                                                             password,
                                                                             callsign,
                                                                             filename=lotw_adif_new_qsos_file_name,
                                                                             qso_qsorxsince=qso_since)
                    if new_lotw_qsos is None:
                        logging.error('failed to fetch new QSOs; in-memory data unchanged')
                    else:
                        new_last_qso_date = new_lotw_qsos_header.get('app_lotw_lastqsorx')
                        logging.info(
                            'New last QSO Received {}, {} QSO records'.format(new_last_qso_date, len(new_lotw_qsos)))
                        lotw_header, lotw_qsos = adif.merge(lotw_header, lotw_qsos, new_lotw_qsos)
                        unsaved_changes = True
                        if new_lotw_qsos_header.get('app_lotw_lastqsorx') is not None:
                            lotw_header['app_lotw_lastqsorx'] = new_lotw_qsos_header.get('app_lotw_lastqsorx')

                        logging.info(f'fetching new QSLs since {qsl_since}')
                        new_lotw_qsls_header, new_lotw_qsls = adif.call_lotw(login=login_callsign,
                                                                             password=password,
                                                                             filename=lotw_adif_new_qsls_file_name,
                                                                             qso_owncall=callsign,
                                                                             qso_qsl='yes',
                                                                             qso_qsldetail='yes',
                                                                             qso_qslsince=qsl_since,
                                                                             qso_query='1'
                                                                             )
                        if new_lotw_qsls is None:
                            logging.error('failed to fetch new QSLs; in-memory data unchanged')
                        else:
                            lotw_header, lotw_qsos = adif.merge(lotw_header, lotw_qsos, new_lotw_qsls)
                            unsaved_changes = True
                            if new_lotw_qsls_header.get('app_lotw_lastqsl') is not None:
                                lotw_header['app_lotw_lastqsl'] = new_lotw_qsls_header.get('app_lotw_lastqsl')
                except Exception as ex:
                    logging.error(f'error during LoTW update: {ex}')
        elif choice == '3':
            password = get_password(password)
            new_dxcc_header, new_dxcc_cards = adif.get_qsl_cards(login_callsign, password, dxcc_qsls_file_name)
            if new_dxcc_cards is None:
                logging.error('failed to download DXCC QSL cards; in-memory data unchanged')
            else:
                dxcc_qsls_header, dxcc_qsl_cards = new_dxcc_header, new_dxcc_cards
        elif choice == '4':  # save lotw qsos data
            if lotw_header is None:
                print('nothing to save, download LoTW QSOs first.')
            else:
                adif.write_adif_file(lotw_header, lotw_qsos, lotw_adif_file_name, abridge_results=False)
                unsaved_changes = False
        elif choice == '5':
            if lotw_header is None or dxcc_qsls_header is None:
                print('need both lotw qsos and dxcc cards in order to merge.  sorry.')
            else:
                lotw_qsos = adif.combine_qsos(lotw_qsos, dxcc_qsl_cards)
                unsaved_changes = True
        elif choice == '6':
            adif_log_analyzer.draw_charts(lotw_qsos, callsign)
        elif choice == '7':
            first_date = get_date('first date', first_date)
            last_date = get_date('last date', last_date)
            adif_log_analyzer.draw_charts(lotw_qsos, callsign, first_date, last_date)
        else:
            print('invalid choice')


if __name__ == '__main__':
    main()
