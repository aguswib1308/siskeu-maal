"""Koreksi lanjutan audit 2026 (temuan 4.4 & 5.1), tanpa mengubah saldo dana.

Jalankan dari folder aplikasi (cwd = /srv/bmt-maal):
    venv/bin/python koreksi_koleksi_20261218.py          # simulasi
    venv/bin/python koreksi_koleksi_20261218.py --jalan  # backup dulu, lalu simpan

  1. Jadwal koleksi 'terkumpul' yang transaksinya sudah dihapus: dicocokkan ulang ke
     setoran donatur yg tersisa di bulan itu, atau dikembalikan ke 'terjadwal'.
  2. Transaksi koleksi lama di akun induk 4.2.2 dipindah ke sub-akun sesuai sumber
     infaq donatur (kencleng -> 4.2.2.02, kotak_infaq -> 4.2.2.01). Jenis dana sama
     (infak tidak terikat), jadi saldo dana tidak berubah.
Idempoten: aman dijalankan ulang.
"""
import sys
import app as A


def main(jalan):
    if jalan:
        print('Backup:', A.create_backup('pra_koreksi_koleksi'))
    conn = A.get_db()

    print('1. Jadwal koleksi tanpa transaksi')
    for k in conn.execute("""SELECT id, donatur_id, bulan, jumlah FROM koleksi_bulanan
                             WHERE status='terkumpul' AND transaksi_id IS NOT NULL
                               AND transaksi_id NOT IN (SELECT id FROM transaksi)""").fetchall():
        A.reset_koleksi_setelah_hapus(conn, k['donatur_id'], k['bulan'] + '-01')
        b = conn.execute("SELECT status, jumlah, transaksi_id FROM koleksi_bulanan WHERE id=?", (k['id'],)).fetchone()
        print(f"  jadwal #{k['id']} donatur {k['donatur_id']} {k['bulan']} Rp {k['jumlah']:,.0f} -> "
              f"{b['status']} (Rp {b['jumlah'] or 0:,.0f}, transaksi {b['transaksi_id']})")

    print('2. Koleksi di akun induk 4.2.2 -> sub-akun')
    induk = conn.execute("SELECT id FROM chart_of_accounts WHERE kode='4.2.2'").fetchone()['id']
    for sumber, kode in A.KODE_COA_KOLEKSI.items():
        sub = conn.execute("SELECT id, jenis_dana FROM chart_of_accounts WHERE kode=?", (kode,)).fetchone()
        n, total = conn.execute("""SELECT COUNT(*), COALESCE(SUM(t.jumlah),0) FROM transaksi t
                                   JOIN donatur d ON d.id=t.donatur_id
                                   WHERE t.coa_id=? AND t.jenis='masuk' AND t.jurnal_id IS NULL
                                     AND d.sumber_infaq=?""", (induk, sumber)).fetchone()
        conn.execute("""UPDATE transaksi SET coa_id=?, jenis_dana=?
                        WHERE coa_id=? AND jenis='masuk' AND jurnal_id IS NULL
                          AND donatur_id IN (SELECT id FROM donatur WHERE sumber_infaq=?)""",
                     (sub['id'], sub['jenis_dana'], induk, sumber))
        print(f'  {sumber}: {n} transaksi, Rp {total:,.0f} -> {kode}')
    sisa = conn.execute("SELECT COUNT(*), COALESCE(SUM(jumlah),0) FROM transaksi WHERE coa_id=?", (induk,)).fetchone()
    print(f'  sisa di induk 4.2.2: {sisa[0]} transaksi, Rp {sisa[1]:,.0f}')

    if jalan:
        conn.commit(); print('DISIMPAN.')
    else:
        conn.rollback(); print('SIMULASI — tidak ada yang disimpan. Tambahkan --jalan untuk menyimpan.')
    conn.close()


if __name__ == '__main__':
    main('--jalan' in sys.argv)
