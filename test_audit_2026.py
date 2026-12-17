"""Uji perbaikan hasil audit transaksi 2026 (docs/audit/):
  1. Donasi mirip (donatur & nominal sama, selisih <=1 hari / klik ganda) ditolak
     di semua jalur input, kecuali dicentang "Bukan input ganda"; setoran rutin
     mingguan tetap lolos.
  2. Koleksi dari HP masuk sub-akun Kencleng/Kotak Infaq, bukan induk 4.2.2.
  3. Hapus transaksi wajib alasan, tercatat di log_hapus, jadwal koleksi ikut
     dikembalikan; leg jurnal tidak bisa dihapus sepotong.
  4. Jurnal: kredit akun penerimaan / dana terikat / tanpa keterangan ditolak.

Jalankan:  python test_audit_2026.py
Memakai database sementara, tidak menyentuh data/keuangan.db.
"""
import os
import sqlite3
import tempfile

_tmpdir = tempfile.mkdtemp(prefix='maal_audit_')
TEST_DB = os.path.join(_tmpdir, 'test_audit.db')

import init_db                                          # noqa: E402
init_db.DB_PATH = TEST_DB
init_db.init()

import app as maal                                      # noqa: E402
maal.DB_PATH = TEST_DB
maal.app.config.update(TESTING=True, SECRET_KEY='uji')
maal.kirim_notifikasi_donasi = lambda conn, trx_id: None   # jangan kirim WA

db = sqlite3.connect(TEST_DB); db.row_factory = sqlite3.Row
coa = lambda kode: db.execute("SELECT id FROM chart_of_accounts WHERE kode=?", (kode,)).fetchone()[0]
KC, KI, INFAK, CY = coa('4.2.2.02'), coa('4.2.2.01'), coa('4.2.2'), coa('4.2.1.06')
SSG_MASUK, SSG_KELUAR, HIBAH, BW = coa('4.2.1.07'), coa('5.5.2.01'), coa('5.2.8'), coa('5.5.5.01')
db.executemany("INSERT INTO donatur (id,nama,sumber_infaq) VALUES (?,?,?)",
               [(1, 'Warmi', 'kencleng'), (2, 'Giman', 'tunai'), (3, 'Toko', 'kotak_infaq')])
db.commit()
n_trx = lambda: db.execute("SELECT COUNT(*) FROM transaksi").fetchone()[0]

c = maal.app.test_client()
with c.session_transaction() as s:
    s['user_id'], s['role'], s['nama'] = 1, 'admin', 'Administrator'

def tambah(**kw):
    data = dict(tanggal='2026-09-08', jenis='masuk', coa_id=KC, donatur_id=1, jumlah='326000')
    data.update(kw)
    return c.post('/admin/transaksi/tambah', data=data, follow_redirects=True).get_data(as_text=True)

# ── 1. Input mirip ───────────────────────────────────────────────────────────
tambah(); assert n_trx() == 1
html = tambah(tanggal='2026-09-09')                       # pola Warmi: besoknya diinput lagi
assert 'Diduga input ganda' in html and n_trx() == 1, html[-500:]
tambah(tanggal='2026-09-09', bukan_ganda='1'); assert n_trx() == 2   # dikonfirmasi -> lolos
tambah(donatur_id=2, coa_id=coa('4.2.2.03'), jumlah='50000', tanggal='2026-10-05')
tambah(donatur_id=2, coa_id=coa('4.2.2.03'), jumlah='50000', tanggal='2026-10-12')  # mingguan
assert n_trx() == 4
# donatur sama, nominal sama, hari sama tapi beda jenis dana (zakat vs infak) -> lolos
tambah(donatur_id=2, coa_id=coa('4.1.1'), jumlah='100000', tanggal='2026-11-10')
tambah(donatur_id=2, coa_id=coa('4.2.1.15'), jumlah='100000', tanggal='2026-11-10')
assert n_trx() == 6
db.execute("DELETE FROM transaksi WHERE tanggal='2026-11-10'"); db.commit()
# klik ganda tanpa donatur (pola Ambulance 1465/1466)
tambah(donatur_id='', coa_id=CY, jumlah='100000', tanggal='2026-09-28')
tambah(donatur_id='', coa_id=CY, jumlah='100000', tanggal='2026-09-28')
assert n_trx() == 5

r = c.post('/api/marketing/transaksi', json=dict(tanggal='2026-09-08', jenis='masuk', coa_id=KC,
                                                donatur_id=1, jumlah='326000'))
assert r.status_code == 409 and r.get_json()['status'] == 'mirip', r.get_json()
r = c.post('/api/marketing/sync', json={'items': [{'id': 'x', 'type': 'transaksi', 'body': dict(
    tanggal='2026-09-08', jenis='masuk', coa_id=KC, donatur_id=1, jumlah='326000')}]}).get_json()
assert r['results'][0]['response']['status'] == 'conflict' and n_trx() == 5, r

# ── 2. Koleksi ke sub-akun ───────────────────────────────────────────────────
db.executemany("INSERT INTO koleksi_bulanan (id,donatur_id,bulan) VALUES (?,?,'2026-12')",
               [(10, 1), (11, 3)]); db.commit()
for kid in (10, 11):
    r = c.post(f'/api/marketing/koleksi/{kid}/catat', json={'aksi': 'terkumpul', 'jumlah': 20000})
    assert r.get_json()['status'] == 'ok', r.get_json()
kol = {r['id']: r for r in db.execute("""SELECT k.id, k.transaksi_id, t.coa_id FROM koleksi_bulanan k
                                         JOIN transaksi t ON t.id=k.transaksi_id""")}
assert kol[10]['coa_id'] == KC and kol[11]['coa_id'] == KI, dict(kol[10])

# ── 3. Hapus: alasan wajib, log, reset koleksi ───────────────────────────────
tid = kol[10]['transaksi_id']
c.post(f'/admin/transaksi/hapus/{tid}', data={})
assert db.execute("SELECT 1 FROM transaksi WHERE id=?", (tid,)).fetchone(), 'tanpa alasan tdk boleh hapus'
c.post(f'/admin/transaksi/hapus/{tid}', data={'alasan': 'uji dobel'})
assert not db.execute("SELECT 1 FROM transaksi WHERE id=?", (tid,)).fetchone()
log = db.execute("SELECT * FROM log_hapus WHERE data_id=?", (tid,)).fetchone()
assert log and log['alasan'] == 'uji dobel' and log['user_id'] == 1 and '20000' in log['data_json']
k = db.execute("SELECT status, transaksi_id, jumlah FROM koleksi_bulanan WHERE id=10").fetchone()
assert k['status'] == 'terjadwal' and k['transaksi_id'] is None and k['jumlah'] is None, dict(k)

# ── 4. Validasi jurnal ───────────────────────────────────────────────────────
def jurnal(debit, kredit, ket='Hibah uji'):
    c.post('/admin/jurnal/tambah', data=dict(tanggal='2026-11-27', debit_coa_id=debit,
                                             kredit_coa_id=kredit, jumlah='500000', keterangan=ket))
    return db.execute("SELECT COUNT(*) FROM jurnal").fetchone()[0]
assert jurnal(CY, INFAK) == 0          # pola jurnal 12: kredit akun penerimaan
assert jurnal(SSG_MASUK, BW) == 0      # pola jurnal 8: pindah dana terikat
assert jurnal(SSG_MASUK, HIBAH, ket='') == 0
assert jurnal(SSG_KELUAR, HIBAH) == 0  # debit bukan akun penerimaan
assert jurnal(SSG_MASUK, HIBAH) == 1   # hibah sah
leg = db.execute("SELECT id FROM transaksi WHERE jurnal_id IS NOT NULL LIMIT 1").fetchone()[0]
c.post(f'/admin/transaksi/hapus/{leg}', data={'alasan': 'x'})
assert db.execute("SELECT COUNT(*) FROM transaksi WHERE jurnal_id IS NOT NULL").fetchone()[0] == 2
jid = db.execute("SELECT id FROM jurnal").fetchone()[0]
c.post(f'/admin/jurnal/hapus/{jid}', data={'alasan': 'uji'})
assert db.execute("SELECT COUNT(*) FROM jurnal").fetchone()[0] == 0
assert db.execute("SELECT COUNT(*) FROM log_hapus WHERE tabel='jurnal'").fetchone()[0] == 1

# halaman tetap render
for url in ('/admin/transaksi?bulan=2026-09', '/admin/jurnal?bulan=2026-11'):
    assert c.get(url).status_code == 200, url

print('SEMUA UJI LOLOS')
