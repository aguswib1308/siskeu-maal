"""Koreksi data hasil audit transaksi 2026 (arahan pengurus 18 Des 2026).

Jalankan dari folder aplikasi (cwd = /srv/bmt-maal):
    venv/bin/python koreksi_audit_20261218.py          # simulasi, tidak menyimpan
    venv/bin/python koreksi_audit_20261218.py --jalan  # backup dulu, lalu simpan

Isi koreksi:
  1. Hapus 8 transaksi dobel yang pasti.
  2. Hapus penyaluran zakat #1855 (2,1 jt) dan #1915 (5 jt).
  3. Jurnal 12 (500 rb, mengkredit 4.2.2, tanpa keterangan) dihapus lalu dicatat ulang sbg hibah.
  4. Defisit program MOP & IDHU ditutup hibah dari infak tidak terikat.
  5. Saldo dana amil dibuat 0 per akhir bulan: hibah dari infak tidak terikat.
Semua penghapusan tercatat di log_hapus. Idempoten: aman dijalankan ulang.
"""
import sys
from flask import session
import app as A

DOBEL = [1389, 1390, 1393, 1394, 1492, 1507, 1466, 1147]
ZAKAT_SALAH = [1855, 1915]
ALASAN = 'Koreksi audit 2026 (arahan pengurus 18-12-2026): '
HARI_INI = '2026-12-18'
USER = 1


def saldo_dana(conn, sampai='9999-12-31'):
    sa = A.get_saldo_awal(conn)
    rows = conn.execute("""SELECT jenis_dana, SUM(CASE WHEN jenis='masuk' THEN jumlah ELSE -jumlah END)
                           FROM transaksi WHERE tanggal<=? AND jenis_dana IS NOT NULL GROUP BY jenis_dana""",
                        (sampai,)).fetchall()
    d = {r[0]: r[1] for r in rows}
    return {k: round(d.get(k, 0) + sa.get(k, 0)) for k in A.DANA_TYPES}


def coa(conn, kode):
    return conn.execute("SELECT id FROM chart_of_accounts WHERE kode=?", (kode,)).fetchone()['id']


def hapus_transaksi(conn, tid, alasan):
    row = conn.execute("SELECT * FROM transaksi WHERE id=?", (tid,)).fetchone()
    if not row:
        print(f'  #{tid} sudah tidak ada, lewati')
        return
    A.catat_log_hapus(conn, 'transaksi', row, ALASAN + alasan)
    conn.execute("DELETE FROM transaksi WHERE id=?", (tid,))
    if row['jenis'] == 'masuk' and row['donatur_id']:
        A.reset_koleksi_setelah_hapus(conn, row['donatur_id'], row['tanggal'])
    print(f"  hapus #{tid} {row['tanggal']} {row['jenis']} {row['jenis_dana']} Rp {row['jumlah']:,.0f}")


def sudah_ada(conn, ket):
    return conn.execute("SELECT id FROM jurnal WHERE keterangan=?", (ket,)).fetchone()


def jurnal(conn, tanggal, ket, debit_kode, jumlah):
    if sudah_ada(conn, ket):
        print(f'  sudah ada: {ket}')
        return
    jid = A.buat_jurnal(conn, tanggal, ket, coa(conn, debit_kode), coa(conn, '5.2.8'), jumlah, USER)
    print(f'  jurnal #{jid} {tanggal} Rp {jumlah:,.0f} — {ket}')


def main(jalan):
    if jalan:
        print('Backup:', A.create_backup('pra_koreksi_audit'))
    conn = A.get_db()
    print('Saldo dana SEBELUM:', saldo_dana(conn))

    print('1. Transaksi dobel')
    for t in DOBEL:
        hapus_transaksi(conn, t, 'input ganda (lampiran audit sheet dobel)')
    print('2. Penyaluran zakat salah')
    for t in ZAKAT_SALAH:
        hapus_transaksi(conn, t, 'penyaluran zakat dibatalkan pengurus')

    print('3. Jurnal 12')
    j12 = conn.execute("SELECT * FROM jurnal WHERE id=12").fetchone()
    if j12:
        A.catat_log_hapus(conn, 'jurnal', j12, ALASAN + 'kredit akun penerimaan 4.2.2 & tanpa keterangan; dicatat ulang sbg hibah')
        for leg in conn.execute("SELECT * FROM transaksi WHERE jurnal_id=12").fetchall():
            A.catat_log_hapus(conn, 'transaksi', leg, ALASAN + 'kaki jurnal 12')
        conn.execute("DELETE FROM transaksi WHERE jurnal_id=12")
        conn.execute("DELETE FROM jurnal WHERE id=12")
        print('  jurnal 12 dihapus')
    jurnal(conn, '2026-11-27',
           'Hibah antar-dana: penutup defisit Yatim [CY] November 2026 (dari infak tidak terikat) — pengganti jurnal 12',
           '4.2.1.06', 500000)

    print('4. Defisit program MOP & IDHU')
    groups, _, _ = A._hitung_saldo_program(conn, HARI_INI[:7])
    for kode, akun in (('MOP', '4.2.1.08'), ('IDHU', '4.2.1.02')):
        s = round(groups[kode]['saldo_akhir'])
        print(f'  saldo {kode}: {s:,}')
        if s < 0:
            jurnal(conn, HARI_INI, f'Hibah antar-dana: penutup defisit program [{kode}] Desember 2026 (dari infak tidak terikat)',
                   akun, -s)

    print('5. Dana amil jadi 0 per akhir bulan')
    nama_bulan = ['', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus',
                  'September', 'Oktober', 'November', 'Desember']
    for m in range(1, 13):
        bulan = f'2026-{m:02d}'
        tgl = min(A._last_day(bulan), HARI_INI)
        s = saldo_dana(conn, tgl)['amil']
        if s < 0:
            jurnal(conn, tgl, f'Hibah antar-dana: penutup beban operasional amil {nama_bulan[m]} 2026 (dari infak tidak terikat)',
                   '4.3.3', -s)

    akhir = saldo_dana(conn)
    print('Saldo dana SESUDAH:', akhir)
    groups, tt, _ = A._hitung_saldo_program(conn, HARI_INI[:7])
    print('  MOP', round(groups['MOP']['saldo_akhir']), '| IDHU', round(groups['IDHU']['saldo_akhir']),
          '| CY', round(groups['CY']['saldo_akhir']), '| tidak terikat', round(tt['saldo_akhir']))
    print('Akun kas:', [(a['nama'], round(a['saldo'])) for a in A.saldo_akun_kas(conn, '9999-12-31')])
    if jalan:
        conn.commit(); print('DISIMPAN.')
    else:
        conn.rollback(); print('SIMULASI — tidak ada yang disimpan. Tambahkan --jalan untuk menyimpan.')
    conn.close()


if __name__ == '__main__':
    with A.app.test_request_context():
        session['user_id'] = USER
        main('--jalan' in sys.argv)
