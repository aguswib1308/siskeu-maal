# Rencana Arsip Dokumentasi Kegiatan Baitul Maal

*Disusun 18 Des 2026. Status: rencana, belum dikerjakan.*

## 1. Kondisi sekarang

**Aplikasi maal belum punya wadah dokumentasi.** Yang ada hanya teks:

| Yang sudah ada | Keterbatasan |
|---|---|
| Kolom `nama_kegiatan`, `lokasi`, `jumlah_mustahik` di transaksi penyaluran | Hanya 42 dari 366 penyaluran yang diisi; tidak bisa menyimpan foto/berkas |
| Laporan Kegiatan Penyaluran, Laporan LAZ Pusat (lembar kegiatan) | Rekap angka, tanpa bukti visual |
| Tabel `renstra_kegiatan` (rencana kegiatan tahunan) | Belum pernah dipakai (0 baris) |
| Data transaksi | Baru mulai 31 Des 2025, jadi kegiatan tahun-tahun sebelumnya **tidak ada di aplikasi sama sekali** |

Satu-satunya unggahan berkas di aplikasi adalah impor Excel donatur/penerima dan impor database.

Di mini PC sudah tersedia:

| Sumber daya | Kondisi |
|---|---|
| SSD sistem (NVMe 238 GB) | Terpakai 28 GB, **sisa 194 GB** |
| HDD 1 TB `/mnt/backup` | Terpakai 2,3 GB; khusus backup |
| Folder bersama Samba `\\192.168.1.200\Umum` | Aktif, bisa dipakai untuk menyetor berkas lama |
| Immich (galeri foto) | Terpasang, tetapi hanya bisa dibuka dari LAN kantor dan tidak ikut backup |
| Backup harian 02.30 ke HDD + Google Drive (restic) | Aktif; kuota Google Drive terbatas |

Foto lama kemungkinan tersebar di HP petugas, grup WhatsApp, OneDrive, dan PC kantor.

## 2. Tujuan

1. Satu tempat untuk semua dokumentasi kegiatan (foto, PDF proposal/LPJ/berita acara, tautan video), **termasuk kegiatan tahun-tahun lalu**.
2. Bisa dibuka dari aplikasi maal, dari kantor maupun dari luar (lewat `maal.bmtamalmuslim.web.id`).
3. Terhubung ke data keuangan: dari transaksi penyaluran bisa langsung melihat bukti kegiatannya, dan sebaliknya.
4. Mendukung laporan LAZ Pusat, laporan ke donatur, dan bahan media sosial/website.
5. Aman: hanya pengguna yang login yang bisa melihat; semua berkas ikut backup.

## 3. Pilihan pendekatan

| | A. Modul di dalam aplikasi maal **(disarankan)** | B. Album Immich, ditautkan dari maal | C. Folder Samba saja |
|---|---|---|---|
| Akses dari luar kantor | Ya (domain maal) | Tidak (Immich hanya LAN) | Tidak |
| Terhubung ke transaksi & laporan | Ya | Hanya tautan | Tidak |
| Dokumen PDF (proposal, LPJ) | Ya | Kurang cocok | Ya |
| Hak akses | Ikut login maal | Akun Immich terpisah | Akun Samba |
| Pekerjaan | Paling banyak (modul baru) | Sedang | Hampir nol |
| Backup | Ikut backup maal | Immich tidak ikut backup | Ikut backup kantor |

**Rekomendasi: A.** Kebutuhan utamanya adalah bisa diakses lewat aplikasi dan terhubung ke keuangan, dan hanya A yang memenuhi keduanya. Folder Samba (C) tetap dipakai sebagai **pintu masuk berkas lama** untuk impor massal (Fase 2).

## 4. Rancangan (pendekatan A)

### 4.1 Data

**Tabel `kegiatan`**: satu baris per kegiatan, berdiri sendiri, tidak wajib punya transaksi, supaya kegiatan tahun lalu tetap bisa diarsip.

| Kolom | Isi |
|---|---|
| `tanggal`, `tanggal_selesai` | Tanggal kegiatan (selesai opsional untuk kegiatan beberapa hari) |
| `nama`, `deskripsi` | Judul dan cerita singkat kegiatan |
| `program_key` | Program (kode CY, SSG, MOP…, atau zakat/tidak terikat); sama dengan kunci di Renstra |
| `lokasi`, `jumlah_mustahik` | |
| `renstra_kegiatan_id` | Opsional: menandai rencana Renstra yang terlaksana |
| `sumber` | `aplikasi` (dicatat langsung) atau `arsip` (impor dokumentasi lama) |
| `dibuat_oleh`, `dibuat_at` | |

**Tabel `kegiatan_berkas`**: banyak berkas per kegiatan.

| Kolom | Isi |
|---|---|
| `kegiatan_id` | |
| `jenis` | `foto`, `dokumen`, `video_link` |
| `nama_berkas`, `path`, `ukuran`, `sha256` | `sha256` untuk menolak unggahan ganda |
| `keterangan`, `sampul` | Keterangan foto; satu foto ditandai sampul |
| `diunggah_oleh`, `diunggah_at` | |

**Kolom baru `transaksi.kegiatan_id`** (opsional) menghubungkan penyaluran ke kegiatannya. Satu kegiatan bisa punya beberapa transaksi, misalnya santunan dibayar dari dua program. Kolom teks `nama_kegiatan` yang lama tetap ada dan dipakai untuk usulan otomatis saat menautkan.

### 4.2 Penyimpanan berkas

- Lokasi: `/srv/bmt-maal/data/dokumentasi/<tahun>/<id-kegiatan>/` di SSD. Ini **di luar folder `static`**, jadi berkas tidak bisa dibuka tanpa login: aplikasi menyajikannya lewat rute yang dicek login.
- Foto dikecilkan saat diunggah: sisi terpanjang 1600 px, JPEG kualitas 80 (sekitar 200–400 KB per foto), ditambah gambar mini 320 px untuk galeri. Dokumen PDF disimpan apa adanya, maksimal 20 MB per berkas.
- Video **tidak diunggah**; cukup tautan YouTube/Drive/Instagram, karena satu video bisa ratusan MB.
- Perkiraan kebutuhan: 30 kegiatan/tahun × 25 foto × 0,3 MB ≈ **0,25 GB per tahun**. Untuk 10 tahun arsip ditambah dokumen, kurang dari 5 GB, jauh di bawah sisa SSD 194 GB.
- Dependensi baru: **Pillow** (untuk mengecilkan foto). Ini satu-satunya tambahan.

### 4.3 Halaman di aplikasi

| Halaman | Isi |
|---|---|
| **Menu "Dokumentasi Kegiatan"** (sidebar admin) | Daftar kartu kegiatan dengan foto sampul; saring per tahun, program, kata kunci; urut terbaru |
| **Detail kegiatan** | Galeri foto (klik untuk perbesar), daftar dokumen, tautan video, transaksi penyaluran terkait beserta total dana, tombol unduh semua (ZIP) |
| **Tambah/ubah kegiatan** | Form + unggah banyak foto sekaligus (bisa dari kamera HP) |
| **Transaksi penyaluran** | Ikon kamera di baris transaksi yang sudah punya dokumentasi; pilihan "tautkan ke kegiatan" |
| **Laporan Kegiatan Penyaluran** | Kolom jumlah foto + tautan ke detail kegiatan |
| **Renstra** | Rencana yang sudah punya kegiatan otomatis bertanda *terlaksana* |
| **HP marketing** | Unggah foto kegiatan dari lapangan (Fase 3) |

Hak akses: admin bisa semua. Marketing bisa melihat dan menambah foto, tetapi tidak bisa menghapus. Menghapus berkas atau kegiatan wajib alasan dan tercatat di `log_hapus`, sama seperti transaksi; berkasnya dipindah ke folder `_terhapus`, tidak langsung dibuang.

### 4.4 Backup

- Folder `data/dokumentasi` ikut backup harian maal ke HDD `/mnt/backup`.
- Ke Google Drive lewat restic yang sudah ada: berkas foto tidak berubah setelah diunggah, jadi restic hanya mengirim berkas baru. Perlu dicek kuota Drive saat Fase 2 (impor arsip lama).
- Backup database maal di menu Backup aplikasi **tidak** menyertakan berkas foto, supaya tetap kecil; berkas foto dibackup oleh backup server.

## 5. Tahapan

### Fase 1: Modul dasar (± 2–3 hari kerja)
1. Tabel `kegiatan`, `kegiatan_berkas`, kolom `transaksi.kegiatan_id` (migrasi aman, tidak mengubah data lama).
2. Halaman daftar, detail, tambah/ubah kegiatan, unggah foto & PDF, tautan video.
3. Pengecilan foto + gambar mini, tolak berkas ganda (sha256), batas ukuran & jenis berkas (hanya JPG/PNG/HEIC/WebP/PDF).
4. Rute penyaji berkas yang dicek login.
5. Tautan dua arah transaksi ↔ kegiatan.
6. Uji otomatis (unggah, berkas ganda, akses tanpa login ditolak, hapus wajib alasan) + masuk backup server.

### Fase 2: Impor arsip lama (± 1 hari kerja, lalu dicicil petugas)
1. Petugas mengumpulkan foto/berkas lama ke folder bersama `\\192.168.1.200\Umum\Arsip Kegiatan Maal\`, satu folder per kegiatan, dengan nama
   `2023-08-17 Santunan Yatim Desa Sukorejo` (tanggal + nama kegiatan).
2. Skrip impor membaca folder itu: membuat kegiatan (`sumber = arsip`), mengecilkan & memasukkan foto, melewati berkas yang sudah pernah masuk, lalu mencetak laporan apa yang masuk dan apa yang dilewati. Ada mode simulasi dulu, sama seperti skrip koreksi audit.
3. Bila tanggal foto tidak diketahui, skrip bisa memakai tanggal dari data EXIF kamera.
4. Petugas melengkapi deskripsi, program, lokasi, dan jumlah mustahik lewat aplikasi.

### Fase 3: Pemakaian rutin (± 1–2 hari kerja)
1. Unggah foto dari HP marketing langsung setelah kegiatan.
2. Pengingat di halaman transaksi: penyaluran di atas nominal tertentu (mis. Rp 1 jt) yang belum punya dokumentasi diberi tanda.
3. Ekspor "paket laporan kegiatan" (PDF ringkas: data kegiatan + 4–6 foto + total dana) untuk donatur/LAZ Pusat.
4. (Opsional) Sebagian foto ditandai *publik* untuk ditampilkan di halaman Baitul Maal website.

## 6. Keputusan yang dibutuhkan dari pengurus

1. **Setuju pendekatan A** (modul di aplikasi maal)?
2. **Sejak tahun berapa** arsip lama mau dikumpulkan, dan siapa petugas yang mengumpulkan?
3. **Hak marketing**: boleh menambah foto saja, atau juga membuat kegiatan baru?
4. **Privasi mustahik**: foto penerima (terutama anak yatim) hanya untuk internal, atau sebagian boleh dipublikasikan dengan izin?
5. **Batas wajib dokumentasi**: penyaluran mulai nominal berapa yang wajib berfoto (Fase 3)?

## 7. Risiko & batasan

- **Foto lama yang tercecer** adalah pekerjaan terbesar, dan itu pekerjaan manusia (mengumpulkan & memberi nama folder), bukan pekerjaan aplikasi.
- **Kuota Google Drive** untuk backup bisa terlampaui bila arsip lama sangat besar; pemantauan sudah ada (peringatan server & monitor backup).
- **Privasi**: foto mustahik termasuk data pribadi; karena itu berkas tidak ditaruh di folder publik dan aksesnya lewat login.
- Video tidak disimpan di server (hanya tautan), sehingga bergantung pada layanan luar.
