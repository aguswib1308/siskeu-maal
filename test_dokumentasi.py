"""Uji modul Dokumentasi Kegiatan:
  1. Kegiatan dibuat (termasuk tanggal lama 2012), validasi form.
  2. Unggah foto dikecilkan + gambar mini; PDF disimpan; jenis lain & berkas palsu ditolak;
     berkas yang sama persis ditolak walau di kegiatan lain; foto pertama jadi sampul.
  3. Berkas hanya bisa dibuka setelah login.
  4. Dokumentasi dari baris transaksi penyaluran + tautkan/lepas + filter belum berfoto.
  5. Hapus berkas/kegiatan wajib alasan, tercatat di log_hapus, berkas dipindah ke _terhapus.

Jalankan:  python test_dokumentasi.py   (database & folder sementara)
"""
import io
import os
import sqlite3
import tempfile
import zipfile

from PIL import Image

_tmp = tempfile.mkdtemp(prefix='maal_dok_')
TEST_DB = os.path.join(_tmp, 'uji.db')

import init_db                                          # noqa: E402
init_db.DB_PATH = TEST_DB
init_db.init()
import app as maal                                      # noqa: E402
maal.DB_PATH = TEST_DB
maal.app.config.update(TESTING=True, SECRET_KEY='uji')
maal.kirim_notifikasi_donasi = lambda conn, trx_id: None
DOK = maal._dok_dir()
assert DOK == os.path.join(_tmp, 'dokumentasi')

db = sqlite3.connect(TEST_DB); db.row_factory = sqlite3.Row
coa = lambda kode: db.execute("SELECT id FROM chart_of_accounts WHERE kode=?", (kode,)).fetchone()[0]

c = maal.app.test_client()
with c.session_transaction() as s:
    s['user_id'], s['role'], s['nama'] = 1, 'admin', 'Administrator'


def jpg(w=3000, h=2000, warna=(200, 30, 30)):
    b = io.BytesIO(); Image.new('RGB', (w, h), warna).save(b, 'JPEG'); return b.getvalue()


def unggah(kid, nama, isi):
    r = c.post(f'/admin/kegiatan/{kid}/unggah', data={'berkas': (io.BytesIO(isi), nama)},
               content_type='multipart/form-data')
    return r.status_code, r.get_json()


# ── 1. Buat kegiatan ─────────────────────────────────────────────────────────
c.post('/admin/kegiatan/simpan', data={'tanggal': '2012-08-17', 'nama': ''})
assert c.get('/admin/kegiatan').status_code == 200          # tabel dibuat malas
assert db.execute("SELECT COUNT(*) FROM kegiatan").fetchone()[0] == 0
c.post('/admin/kegiatan/simpan', data={'tanggal': '2012-08-17', 'tanggal_selesai': '2012-08-01', 'nama': 'x'})
assert db.execute("SELECT COUNT(*) FROM kegiatan").fetchone()[0] == 0
r = c.post('/admin/kegiatan/simpan', data={'tanggal': '2012-08-17', 'nama': 'Santunan Yatim 2012',
                                          'program_key': 'CY', 'lokasi': 'Sukorejo', 'jumlah_mustahik': '40'})
k1 = db.execute("SELECT id FROM kegiatan").fetchone()[0]
assert r.headers['Location'].endswith(f'/admin/kegiatan/{k1}')

# ── 2. Unggah ────────────────────────────────────────────────────────────────
st, j = unggah(k1, 'foto1.jpg', jpg())
assert st == 200 and j['ok'], j
b1 = db.execute("SELECT * FROM kegiatan_berkas WHERE id=?", (j['id'],)).fetchone()
assert b1['jenis'] == 'foto' and b1['sampul'] == 1 and b1['path'].startswith('2012/')
with Image.open(os.path.join(DOK, b1['path'])) as besar, Image.open(os.path.join(DOK, b1['path'][:-4] + '_m.jpg')) as mini:
    assert max(besar.size) == 1600 and max(mini.size) == 320, (besar.size, mini.size)
st, j = unggah(k1, 'foto2.png', jpg(800, 600, (0, 90, 200)))       # PNG pun diterima (isi diperiksa Pillow)
assert st == 200
assert db.execute("SELECT sampul FROM kegiatan_berkas WHERE id=?", (j['id'],)).fetchone()[0] == 0
assert unggah(k1, 'lpj.pdf', b'%PDF-1.4 uji')[0] == 200
assert unggah(k1, 'virus.exe', b'MZ')[0] == 400
assert unggah(k1, 'palsu.pdf', b'bukan pdf')[0] == 400
assert unggah(k1, 'palsu.jpg', b'bukan gambar')[0] == 400
c.post('/admin/kegiatan/simpan', data={'tanggal': '2026-12-18', 'nama': 'Kegiatan lain'})
k2 = db.execute("SELECT MAX(id) FROM kegiatan").fetchone()[0]
st, j = unggah(k2, 'salinan.jpg', jpg())                              # foto sama persis
assert st == 400 and 'Santunan Yatim 2012' in j['pesan'], j
assert db.execute("SELECT COUNT(*) FROM kegiatan_berkas").fetchone()[0] == 3
c.post(f'/admin/kegiatan/{k1}/video', data={'url': 'javascript:alert(1)'})
c.post(f'/admin/kegiatan/{k1}/video', data={'url': 'https://youtu.be/abc', 'keterangan': 'Video'})
assert db.execute("SELECT COUNT(*) FROM kegiatan_berkas WHERE jenis='video_link'").fetchone()[0] == 1
foto2 = db.execute("SELECT id FROM kegiatan_berkas WHERE nama_berkas='foto2.png'").fetchone()[0]
c.post(f'/admin/kegiatan/berkas/{foto2}/ubah', data={'sampul': '1'})
assert [r[0] for r in db.execute("SELECT id FROM kegiatan_berkas WHERE sampul=1")] == [foto2]
c.post(f'/admin/kegiatan/berkas/{foto2}/ubah', data={'keterangan': 'Penyerahan', 'izin_publikasi': '1'})
assert tuple(db.execute("SELECT keterangan, izin_publikasi FROM kegiatan_berkas WHERE id=?", (foto2,)).fetchone()) == ('Penyerahan', 1)
z = zipfile.ZipFile(io.BytesIO(c.get(f'/admin/kegiatan/{k1}/zip').data))
assert len(z.namelist()) == 4 and 'tautan_video.txt' in z.namelist(), z.namelist()

# ── 3. Akses berkas ──────────────────────────────────────────────────────────
for u in (f'/dokumentasi/berkas/{b1["id"]}', f'/dokumentasi/berkas/{b1["id"]}?mini=1'):
    with c.get(u) as r:
        assert r.status_code == 200 and r.mimetype == 'image/jpeg'
tamu = maal.app.test_client()
assert tamu.get(f'/dokumentasi/berkas/{b1["id"]}').status_code == 302    # dialihkan ke login
assert tamu.get('/admin/kegiatan').status_code == 302

# ── 4. Dari transaksi + tautkan ──────────────────────────────────────────────
db.executemany("INSERT INTO transaksi (tanggal,jenis,jenis_dana,coa_id,jumlah,nama_kegiatan) VALUES (?,?,?,?,?,?)",
               [('2026-12-10', 'keluar', 'infak_terikat', coa('5.5.4.01'), 500000, 'Santunan Desember'),
                ('2026-12-10', 'keluar', 'infak_terikat', coa('5.5.4.01'), 250000, 'Santunan Desember'),
                ('2026-12-12', 'keluar', 'zakat', coa('5.1.2'), 100000, None)])
db.commit()
t1, t2, t3 = [r[0] for r in db.execute("SELECT id FROM transaksi ORDER BY id")]
html = c.get('/admin/transaksi?bulan=2026-12&perlu_foto=1').get_data(as_text=True)
assert html.count('Belum berdokumentasi — unggah') == 3
c.post(f'/admin/kegiatan/dari-transaksi/{t1}')
k3 = db.execute("SELECT kegiatan_id FROM transaksi WHERE id=?", (t1,)).fetchone()[0]
k = db.execute("SELECT * FROM kegiatan WHERE id=?", (k3,)).fetchone()
assert (k['nama'], k['tanggal'], k['program_key']) == ('Santunan Desember', '2026-12-10', 'CY'), dict(k)
c.post(f'/admin/kegiatan/dari-transaksi/{t2}')          # kegiatan & tanggal sama -> ikut kegiatan yg sama
assert db.execute("SELECT kegiatan_id FROM transaksi WHERE id=?", (t2,)).fetchone()[0] == k3
assert f'k{t3}"' in c.get(f'/admin/kegiatan/{k3}').get_data(as_text=True)   # muncul sbg kandidat
c.post(f'/admin/kegiatan/{k3}/tautkan', data={'transaksi_id': [str(t3)]})
assert db.execute("SELECT kegiatan_id FROM transaksi WHERE id=?", (t3,)).fetchone()[0] == k3
c.post(f'/admin/kegiatan/{k3}/lepas/{t3}')
assert db.execute("SELECT kegiatan_id FROM transaksi WHERE id=?", (t3,)).fetchone()[0] is None
html = c.get('/admin/transaksi?bulan=2026-12&perlu_foto=1').get_data(as_text=True)
assert html.count('Belum berdokumentasi — unggah') == 1

# ── 5. Hapus ─────────────────────────────────────────────────────────────────
c.post(f'/admin/kegiatan/berkas/{b1["id"]}/hapus', data={'alasan': ''})
assert db.execute("SELECT COUNT(*) FROM kegiatan_berkas WHERE id=?", (b1['id'],)).fetchone()[0] == 1
c.post(f'/admin/kegiatan/berkas/{b1["id"]}/hapus', data={'alasan': 'buram'})
assert db.execute("SELECT COUNT(*) FROM kegiatan_berkas WHERE id=?", (b1['id'],)).fetchone()[0] == 0
assert not os.path.exists(os.path.join(DOK, b1['path']))
assert os.path.exists(os.path.join(DOK, '_terhapus', b1['path']))
c.post(f'/admin/kegiatan/{k3}/hapus', data={'alasan': 'salah buat'})
assert db.execute("SELECT COUNT(*) FROM kegiatan WHERE id=?", (k3,)).fetchone()[0] == 0
assert db.execute("SELECT COUNT(*) FROM transaksi WHERE kegiatan_id IS NOT NULL").fetchone()[0] == 0
assert db.execute("SELECT COUNT(*) FROM transaksi").fetchone()[0] == 3                 # transaksi tetap ada
assert db.execute("SELECT COUNT(*) FROM log_hapus WHERE tabel LIKE 'kegiatan%'").fetchone()[0] == 2

for url in ('/admin/kegiatan', '/admin/kegiatan?tahun=2012&q=Yatim', f'/admin/kegiatan/{k1}',
            f'/admin/kegiatan/{k1}/ubah', '/admin/kegiatan/baru'):
    assert c.get(url).status_code == 200, url
print('SEMUA UJI LOLOS')
