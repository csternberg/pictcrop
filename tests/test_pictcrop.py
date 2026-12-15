import os
import stat
from pathlib import Path

import pytest
from PIL import Image

from pictcrop.cli import main, normalize

W, H = 200, 100


def make(path: Path, fmt=None, size=(W, H), color=(200, 30, 30)):
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color)
    img.save(path, format=fmt)
    return path


def size_of(path: Path):
    with Image.open(path) as im:
        return im.size, im.format


@pytest.fixture
def work(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_normalize_case():
    assert normalize(["-X", "100", "-y", "-5", "-C", "--Cropped"]) == ["-x", "100", "-y", "-5", "-c", "--cropped"]


def test_x_is_left_right_y_is_top_bottom(work):
    make(work / "a.png")
    assert main(["-c", "-x", "10", "-y", "20"]) == 0
    assert size_of(work / "a_cropped.png") == ((W - 10, H - 20), "PNG")
    make(work / "b.png")
    assert main(["b.png", "-x", "-30", "-y", "-5"]) == 0
    assert size_of(work / "b_cropped.png")[0] == (W - 30, H - 5)


def test_crop_removes_correct_side(work):
    img = Image.new("RGB", (W, H), (0, 0, 255))
    img.paste((255, 0, 0), (0, 0, 10, H))  # red 10px strip on the left
    img.save(work / "s.png")
    main(["s.png", "-x", "10"])
    with Image.open(work / "s_cropped.png") as out:
        assert out.getpixel((0, 0)) == (0, 0, 255)  # red strip gone
    main(["s.png", "-x", "-10", "-w"])
    with Image.open(work / "s_cropped.png") as out:
        assert out.getpixel((0, 0)) == (255, 0, 0)  # strip kept, right side removed


def test_all_sides_from_original(work):
    make(work / "a.png")
    assert main(["-c", "-X", "10", "-X", "-10", "-Y", "20", "-Y", "-20"]) == 0
    assert size_of(work / "a_cropped.png")[0] == (W - 20, H - 40)


@pytest.mark.parametrize("name,fmt", [
    ("a.jpg", "JPEG"), ("a.png", "PNG"), ("a.bmp", "BMP"), ("a.gif", "GIF"),
    ("a.tif", "TIFF"), ("a.webp", "WEBP"),
])
def test_formats_preserved(work, name, fmt):
    make(work / name, fmt=fmt)
    assert main(["-c", "-x", "10"]) == 0
    stem, ext = name.split(".")
    out = work / f"{stem}_cropped.{ext}"
    assert size_of(out) == ((W - 10, H), fmt)


def test_animated_gif_keeps_frames(work):
    frames = [Image.new("RGB", (W, H), c) for c in [(255, 0, 0), (0, 255, 0), (0, 0, 255)]]
    frames[0].save(work / "anim.gif", save_all=True, append_images=frames[1:], duration=[50, 60, 70], loop=0)
    assert main(["anim.gif", "-y", "10"]) == 0
    with Image.open(work / "anim_cropped.gif") as out:
        assert out.n_frames == 3
        assert out.size == (W, H - 10)


def test_too_small_is_skipped_and_logged_but_others_processed(work, capsys):
    make(work / "big.png", size=(200, 100))
    make(work / "tiny.png", size=(20, 20))
    assert main(["-c", "-x", "50"]) == 1
    assert (work / "big_cropped.png").exists()
    assert not (work / "tiny_cropped.png").exists()
    err = capsys.readouterr().err
    assert "tiny.png" in err and "would leave" in err
    log = (work / "pictcrop_errors.log").read_text(encoding="utf-8")
    assert "tiny.png" in log and "would leave" in log


def test_crop_to_exactly_zero_is_an_error(work):
    make(work / "a.png", size=(50, 50))
    assert main(["a.png", "-x", "25", "-x", "-25"]) == 1
    assert not (work / "a_cropped.png").exists()


def test_invalid_image_is_logged_and_skipped(work):
    (work / "fake.jpg").write_text("this is just text")
    make(work / "good.jpg", fmt="JPEG")
    assert main(["-c", "-y", "10"]) == 1
    assert (work / "good_cropped.jpg").exists()
    assert not (work / "fake_cropped.jpg").exists()
    assert "fake.jpg" in (work / "pictcrop_errors.log").read_text(encoding="utf-8")


def test_truncated_image_is_logged(work):
    make(work / "ok.png")
    data = (work / "ok.png").read_bytes()
    (work / "cut.png").write_bytes(data[: len(data) // 2])
    main(["-c", "-x", "5"])
    assert not (work / "cut_cropped.png").exists()
    assert "cut.png" in (work / "pictcrop_errors.log").read_text(encoding="utf-8")


def test_non_image_files_ignored_silently(work):
    (work / "notes.txt").write_text("hello")
    make(work / "a.png")
    assert main(["-c", "-x", "5"]) == 0
    assert not (work / "pictcrop_errors.log").exists()


def test_existing_target_gets_numbered_name_unless_w(work):
    make(work / "a.png")
    make(work / "a_cropped.png", size=(5, 5))
    assert main(["a.png", "-x", "10"]) == 0
    assert size_of(work / "a_cropped.png")[0] == (5, 5)  # untouched
    assert size_of(work / "a_cropped_001.png")[0] == (W - 10, H)
    assert main(["a.png", "-x", "20"]) == 0
    assert size_of(work / "a_cropped_002.png")[0] == (W - 20, H)
    assert main(["a.png", "-x", "10", "-w"]) == 0  # -w overwrites the plain name
    assert size_of(work / "a_cropped.png")[0] == (W - 10, H)
    assert not (work / "a_cropped_003.png").exists()


def test_numbering_reserves_names_within_one_run(work):
    from pictcrop.batch import unique_destination

    reserved = set()
    first = unique_destination(work / "x_cropped.png", reserved)
    second = unique_destination(work / "x_cropped.png", reserved)  # nothing written yet
    assert first.name == "x_cropped.png"
    assert second.name == "x_cropped_001.png"


def test_dry_run_reports_numbered_name_without_writing(work, capsys):
    make(work / "a.png")
    make(work / "a_cropped.png", size=(5, 5))
    assert main(["a.png", "-x", "10", "-n"]) == 0
    assert "a_cropped_001.png" in capsys.readouterr().out
    assert not (work / "a_cropped_001.png").exists()


def test_cropped_files_skipped_by_default_and_processed_with_flag(work):
    make(work / "a_cropped.png")
    assert main(["-c", "-x", "10"]) == 0
    assert not (work / "a_cropped_cropped.png").exists()
    assert main(["-c", "-x", "10", "--cropped"]) == 0
    assert (work / "a_cropped_cropped.png").exists()


def test_mask_selects_files_and_implies_current_folder(work):
    for n in ["Hawaii2015_1.jpg", "Hawaii2015_2.JPG", "Paris.jpg"]:
        make(work / n, fmt="JPEG")
    assert main(["Hawaii2015*.jpg", "-x", "10"]) == 0
    assert (work / "Hawaii2015_1_cropped.jpg").exists()
    assert (work / "Hawaii2015_2_cropped.JPG").exists()  # case-insensitive, extension case kept
    assert not (work / "Paris_cropped.jpg").exists()


def test_current_is_not_recursive_but_R_is(work):
    make(work / "top.png")
    make(work / "sub" / "deep.png")
    main(["-c", "-x", "10"])
    assert (work / "top_cropped.png").exists()
    assert not (work / "sub" / "deep_cropped.png").exists()
    main(["-R", "-x", "10", "-w"])
    assert (work / "sub" / "deep_cropped.png").exists()


def test_out_folder_mirrors_structure_and_is_not_rescanned(work):
    make(work / "a" / "x.png")
    make(work / "b" / "x.png")
    assert main(["-r", "-x", "10", "-o", "out"]) == 0
    assert (work / "out" / "a" / "x_cropped.png").exists()
    assert (work / "out" / "b" / "x_cropped.png").exists()
    assert not (work / "a" / "x_cropped.png").exists()
    # second run with -w: the out folder must not be picked up as input
    assert main(["-r", "-x", "10", "-o", "out", "-w", "--cropped"]) == 0
    assert not (work / "out" / "out").exists()
    assert not list((work / "out").rglob("*_cropped_cropped.png"))


def test_dry_run_writes_nothing(work, capsys):
    make(work / "a.png")
    make(work / "tiny.png", size=(5, 5))
    main(["-c", "-x", "10", "-n"])
    assert not (work / "a_cropped.png").exists()
    assert not (work / "pictcrop_errors.log").exists()
    assert "would crop" in capsys.readouterr().out


def test_write_protected_existing_target(work):
    make(work / "a.png")
    target = make(work / "a_cropped.png", size=(5, 5))
    os.chmod(target, stat.S_IREAD)
    try:
        assert main(["a.png", "-x", "10", "-w"]) == 1
        assert size_of(target)[0] == (5, 5)
        assert "write protected" in (work / "pictcrop_errors.log").read_text(encoding="utf-8")
    finally:
        os.chmod(target, stat.S_IWRITE | stat.S_IREAD)


def test_output_dir_cannot_be_created(work):
    make(work / "a.png")
    (work / "blocker").write_text("a file where a folder should be")
    assert main(["a.png", "-x", "10", "-o", "blocker"]) == 1
    assert (work / "pictcrop_errors.log").exists()


def test_exif_rotation_applied_before_crop(work):
    img = Image.new("RGB", (200, 100), (0, 0, 255))
    exif = Image.Exif()
    exif[0x0112] = 6  # displayed rotated: 100 wide x 200 tall
    img.save(work / "rot.jpg", exif=exif)
    assert main(["rot.jpg", "-y", "50"]) == 0  # 50 px off the *displayed* top
    with Image.open(work / "rot_cropped.jpg") as out:
        assert out.size == (100, 150)
        assert out.getexif().get(0x0112, 1) == 1


def test_usage_errors(work, capsys):
    with pytest.raises(SystemExit):
        main(["-c"])  # nothing to crop
    with pytest.raises(SystemExit):
        main(["-x", "5"])  # no files selected
    with pytest.raises(SystemExit):
        main(["-c", "-x", "5", "-x", "6"])  # two positives


# ---------------------------------------------------------------- box command

def test_box_keeps_the_rectangle(work):
    img = Image.new("RGB", (W, H), (0, 0, 255))
    img.paste((255, 0, 0), (50, 20, 90, 40))  # red 40x20 block at (50,20)
    img.save(work / "a.png")
    assert main(["box", "a.png", "--box", "50,20,90,40"]) == 0
    with Image.open(work / "a_cropped.png") as out:
        assert out.size == (40, 20)
        assert out.getpixel((0, 0)) == (255, 0, 0) and out.getpixel((39, 19)) == (255, 0, 0)


def test_box_at_size_equals_box(work):
    make(work / "a.png")
    assert main(["box", "a.png", "--at", "10,20", "--size", "30x40", "-o", "o1"]) == 0
    assert main(["box", "a.png", "--box", "10,20,40,60", "-o", "o2"]) == 0
    assert size_of(work / "o1" / "a_cropped.png")[0] == (30, 40)
    assert size_of(work / "o2" / "a_cropped.png")[0] == (30, 40)


def test_dbox_is_x_dx_y_dy(work):
    img = Image.new("RGB", (W, H), (0, 0, 255))
    img.paste((255, 0, 0), (50, 20, 90, 40))
    img.save(work / "a.png")
    assert main(["box", "a.png", "--dbox", "50,40,20,20"]) == 0  # x=50 dx=40 y=20 dy=20
    with Image.open(work / "a_cropped.png") as out:
        assert out.size == (40, 20)
        assert out.getpixel((0, 0)) == (255, 0, 0) and out.getpixel((39, 19)) == (255, 0, 0)
    assert main(["box", "a.png", "--at", "50,20", "--size", "40,20", "-o", "o"]) == 0
    assert (Image.open(work / "o" / "a_cropped.png").tobytes()
            == Image.open(work / "a_cropped.png").tobytes())


def test_box_outside_image_skipped_logged_unless_clamp(work, capsys):
    make(work / "big.png", size=(200, 100))
    make(work / "small.png", size=(60, 60))
    assert main(["box", "-c", "--box", "10,10,150,90"]) == 1
    assert (work / "big_cropped.png").exists() and not (work / "small_cropped.png").exists()
    assert "extends outside" in (work / "pictcrop_errors.log").read_text(encoding="utf-8")
    assert main(["box", "small.png", "--box", "10,10,150,90", "--clamp"]) == 0
    assert size_of(work / "small_cropped.png")[0] == (50, 50)


def test_box_clamp_with_nothing_left_is_skipped(work):
    make(work / "a.png", size=(50, 50))
    assert main(["box", "a.png", "--box", "60,60,90,90", "--clamp"]) == 1
    assert not (work / "a_cropped.png").exists()


def test_box_applies_to_displayed_orientation(work):
    img = Image.new("RGB", (200, 100), (0, 0, 255))
    exif = Image.Exif()
    exif[0x0112] = 6  # displayed 100 wide x 200 tall
    img.save(work / "rot.jpg", exif=exif)
    assert main(["box", "rot.jpg", "--box", "0,0,100,200"]) == 0
    assert size_of(work / "rot_cropped.jpg")[0] == (100, 200)


def test_box_usage_errors(work):
    make(work / "a.png")
    for bad in (
        ["box", "a.png"],                                   # no rectangle
        ["box", "a.png", "--box", "1,2,3"],                 # wrong count
        ["box", "a.png", "--box", "10,10,5,50"],            # empty
        ["box", "a.png", "--box", "1,2,3,4", "--at", "1,1"],  # both forms
        ["box", "a.png", "--at", "5,5"],                    # --size missing
        ["box", "a.png", "--dbox", "1,2,3"],                # wrong count
        ["box", "a.png", "--dbox", "1,0,1,5"],              # zero width
        ["box", "a.png", "--dbox", "1,5,1,5", "--box", "1,1,5,5"],  # two forms
        ["box", "--box", "1,1,5,5"],                        # no files selected
    ):
        with pytest.raises(SystemExit):
            main(bad)


def test_box_options_case_insensitive(work):
    make(work / "a.png")
    assert main(["BOX", "-C", "-B", "0,0,10,10"]) == 0
    assert size_of(work / "a_cropped.png")[0] == (10, 10)
