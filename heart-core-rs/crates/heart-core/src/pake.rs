//! CPace, the balanced password-authenticated key exchange of the IRTF CFRG
//! (draft-irtf-cfrg-cpace-18), with the cipher suite CPace-RISTR255-SHA512:
//! group ristretto255 (RFC 9496) and hash SHA-512, in the initiator-responder
//! setting, with the explicit key confirmation of its Section 9.4 (HMAC-SHA512,
//! RFC 2104). Claiming uses it so that the claim code never travels (API
//! Standard 10.1 rule 3, 13.2 rule 8).
//!
//! The functions follow the draft's names. The tests check them against the
//! draft's test vectors for ristretto255 (Appendix B.3) and HMAC-SHA512
//! against RFC 4231.
use alloc::vec::Vec;
use curve25519_dalek::ristretto::{CompressedRistretto, RistrettoPoint};
use curve25519_dalek::scalar::Scalar;
use sha2::{Digest, Sha512};

/// The channel identifier `CI` of a HEART claim.
pub const CLAIM_CI: &[u8] = b"heart/v1/provisioning/claim";
/// `G.DSI` of ristretto255.
pub const DSI: &[u8] = b"CPaceRistretto255";
/// `H.s_in_bytes` of SHA-512.
const S_IN_BYTES: usize = 128;

/// `prepend_len`: the LEB128 length, then the bytes.
pub fn prepend_len(data: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(data.len() + 3);
    let mut length = data.len();
    loop {
        if length < 128 {
            out.push(length as u8);
        } else {
            out.push(((length & 0x7f) + 0x80) as u8);
        }
        length >>= 7;
        if length == 0 {
            break;
        }
    }
    out.extend_from_slice(data);
    out
}

/// `lv_cat`: each part with its length in front.
pub fn lv_cat(parts: &[&[u8]]) -> Vec<u8> {
    parts.iter().flat_map(|p| prepend_len(p)).collect()
}

/// `generator_string(DSI, PRS, CI, sid, s_in_bytes)`.
pub fn generator_string(prs: &[u8], ci: &[u8], sid: &[u8]) -> Vec<u8> {
    let zpad = S_IN_BYTES.saturating_sub(1 + prepend_len(prs).len() + prepend_len(DSI).len());
    let zeros = alloc::vec![0u8; zpad];
    lv_cat(&[DSI, prs, &zeros, ci, sid])
}

/// `G.calculate_generator`: SHA-512 of the generator string, mapped to the
/// group with ristretto255's element derivation.
pub fn calculate_generator(prs: &[u8], ci: &[u8], sid: &[u8]) -> RistrettoPoint {
    let hash: [u8; 64] = Sha512::digest(generator_string(prs, ci, sid)).into();
    RistrettoPoint::from_uniform_bytes(&hash)
}

/// `G.sample_scalar` from 32 random bytes: the bits above 252 cleared.
pub fn sample_scalar(mut random: [u8; 32]) -> Scalar {
    random[31] &= 0x0f;
    Scalar::from_bytes_mod_order(random)
}

/// `G.scalar_mult(y, g)`: the encoded share `y * g`.
pub fn scalar_mult(y: &Scalar, g: &RistrettoPoint) -> [u8; 32] {
    (g * y).compress().to_bytes()
}

/// `G.scalar_mult_vfy(y, X)`: `None` where the draft returns `G.I`, that is
/// when `X` does not decode or the product is the neutral element.
pub fn scalar_mult_vfy(y: &Scalar, x: &[u8]) -> Option<[u8; 32]> {
    let point = CompressedRistretto::from_slice(x).ok()?.decompress()?;
    let k = (point * y).compress().to_bytes();
    (k != [0u8; 32]).then_some(k)
}

/// `transcript_ir(Ya, ADa, Yb, ADb)`.
pub fn transcript_ir(ya: &[u8], ada: &[u8], yb: &[u8], adb: &[u8]) -> Vec<u8> {
    let mut t = lv_cat(&[ya, ada]);
    t.extend(lv_cat(&[yb, adb]));
    t
}

/// The intermediate session key: `H.hash(lv_cat(DSI || "_ISK", sid, K) || transcript)`.
pub fn isk(sid: &[u8], k: &[u8], transcript: &[u8]) -> [u8; 64] {
    let mut dsi = DSI.to_vec();
    dsi.extend_from_slice(b"_ISK");
    let mut h = Sha512::new();
    h.update(lv_cat(&[&dsi, sid, k]));
    h.update(transcript);
    h.finalize().into()
}

/// HMAC-SHA512 (RFC 2104).
pub fn hmac_sha512(key: &[u8], message: &[u8]) -> [u8; 64] {
    let mut block = [0u8; 128];
    if key.len() > 128 {
        block[..64].copy_from_slice(&Sha512::digest(key));
    } else {
        block[..key.len()].copy_from_slice(key);
    }
    let pad = |byte: u8| -> [u8; 128] { core::array::from_fn(|i| block[i] ^ byte) };
    let inner = Sha512::new().chain_update(pad(0x36)).chain_update(message).finalize();
    Sha512::new().chain_update(pad(0x5c)).chain_update(inner).finalize().into()
}

/// The key confirmation of Section 9.4: `mac_key = H.hash("CPaceMac" || sid
/// || ISK)`, and a party's tag is `HMAC(mac_key, lv_cat(Y, AD))` over the
/// message it sent.
pub fn confirmation(sid: &[u8], isk: &[u8; 64], y: &[u8], ad: &[u8]) -> [u8; 64] {
    let mac_key: [u8; 64] =
        Sha512::new().chain_update(b"CPaceMac").chain_update(sid).chain_update(isk).finalize().into();
    hmac_sha512(&mac_key, &lv_cat(&[y, ad]))
}

/// Equal in time that does not depend on where the bytes differ.
pub fn same(a: &[u8], b: &[u8]) -> bool {
    a.len() == b.len() && a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

/// The responder's side, in one step: from the initiator's share `ya` and
/// associated data, the responder's share and the session key, or `None`
/// when `ya` is not a valid share.
pub fn respond(
    prs: &[u8],
    ci: &[u8],
    sid: &[u8],
    ya: &[u8],
    ada: &[u8],
    adb: &[u8],
    random: [u8; 32],
) -> Option<([u8; 32], [u8; 64])> {
    let g = calculate_generator(prs, ci, sid);
    let y = sample_scalar(random);
    let yb = scalar_mult(&y, &g);
    let k = scalar_mult_vfy(&y, ya)?;
    Some((yb, isk(sid, &k, &transcript_ir(ya, ada, &yb, adb))))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hex(s: &str) -> Vec<u8> {
        let s: alloc::string::String = s.split_whitespace().collect();
        (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).unwrap()).collect()
    }

    fn arr(s: &str) -> [u8; 32] {
        hex(s).try_into().unwrap()
    }

    #[test]
    fn strings_match_the_draft() {
        assert_eq!(prepend_len(b""), hex("00"));
        assert_eq!(prepend_len(b"1234"), hex("0431323334"));
        let r128: Vec<u8> = (0..128u8).collect();
        assert_eq!(&prepend_len(&r128)[..2], &hex("8001")[..]);
        assert_eq!(lv_cat(&[b"1234", b"5", b"", b"678"]), hex("043132333401350003363738"));
        assert_eq!(
            transcript_ir(b"123", b"PartyA", b"234", b"PartyB"),
            hex("03313233065061727479410332333406506172747942")
        );
    }

    // draft-irtf-cfrg-cpace-18, Appendix B.3.
    const CI: &str = "6f630b425f726573706f6e6465720b415f696e69746961746f72";
    const SID: &str = "7e4b4791d6a8ef019b936c79fb7f2c57";

    #[test]
    fn ristretto255_vectors() {
        let (ci, sid) = (hex(CI), hex(SID));
        let gen = generator_string(b"Password", &ci, &sid);
        assert_eq!(gen.len(), 172);
        let hash = Sha512::digest(&gen);
        assert_eq!(hash.to_vec(), hex("c63a5750e2439c17ccd8213be14fde2f87e1bc637001a97f5929c77b30ea0e08afbc75ace5d3d73b2842a79d01488c5fd7ea30d475ee609545af1bfd1ff77c8e"));
        let g = calculate_generator(b"Password", &ci, &sid);
        assert_eq!(
            g.compress().to_bytes().to_vec(),
            hex("a6fc82c3b8968fbb2e06fee81ca858586dea50d248f0c7ca6a18b0902a30b36b")
        );
        let ya = sample_scalar(arr("da3d23700a9e5699258aef94dc060dfda5ebb61f02a5ea77fad53f4ff0976d08"));
        let yb = sample_scalar(arr("d2316b454718c35362d83d69df6320f38578ed5984651435e2949762d900b80d"));
        let share_a = scalar_mult(&ya, &g);
        let share_b = scalar_mult(&yb, &g);
        assert_eq!(share_a.to_vec(), hex("d40fb265a7abeaee7939d91a585fe59f7053f982c296ec413c624c669308f87a"));
        assert_eq!(share_b.to_vec(), hex("08bcf6e9777a9c313a3db6daa510f2d398403319c2341bd506a92e672eb7e307"));
        let k = scalar_mult_vfy(&ya, &share_b).unwrap();
        assert_eq!(Some(k), scalar_mult_vfy(&yb, &share_a));
        assert_eq!(k.to_vec(), hex("e22b1ef7788f661478f3cddd4c600774fc0f41e6b711569190ff88fa0e607e09"));
        let t = transcript_ir(&share_a, b"ADa", &share_b, b"ADb");
        assert_eq!(t.len(), 74);
        assert_eq!(isk(&sid, &k, &t).to_vec(), hex("4c5469a16b2364c4b944ebc1a79e51d1674ad47db26e8718154f59faebfaa52d8346f30aa58377117eb20d527f2cbc5c76381f7fd372e89df8239f87f2e02ed1"));
        // The responder in one step gives the same.
        let (b, key) = respond(
            b"Password",
            &ci,
            &sid,
            &share_a,
            b"ADa",
            b"ADb",
            arr("d2316b454718c35362d83d69df6320f38578ed5984651435e2949762d900b80d"),
        )
        .unwrap();
        assert_eq!(b, share_b);
        assert_eq!(key, isk(&sid, &k, &t));
    }

    #[test]
    fn scalar_mult_vfy_vectors() {
        let s = sample_scalar(arr("7cd0e075fa7955ba52c02759a6c90dbbfc10e6d40aea8d283e407d88cf538a05"));
        let x = hex("2c3c6b8c4f3800e7aef6864025b4ed79bd599117e427c41bd47d93d654b4a51c");
        assert_eq!(
            scalar_mult_vfy(&s, &x).unwrap().to_vec(),
            hex("7c13645fe790a468f62c39beb7388e541d8405d1ade69d1778c5fe3e7f6b600e")
        );
        assert_eq!(scalar_mult_vfy(&s, &hex("2b3c6b8c4f3800e7aef6864025b4ed79bd599117e427c41bd47d93d654b4a51c")), None);
        assert_eq!(scalar_mult_vfy(&s, &[0u8; 32]), None);
        assert_eq!(scalar_mult_vfy(&s, &[1u8; 31]), None);
    }

    #[test]
    fn hmac_sha512_rfc4231() {
        assert_eq!(hmac_sha512(&[0x0b; 20], b"Hi There").to_vec(), hex("87aa7cdea5ef619d4ff0b4241a1d6cb02379f4e2ce4ec2787ad0b30545e17cdedaa833b7d6b8a702038b274eaea3f4e4be9d914eeb61f1702e696c203a126854"));
        assert_eq!(hmac_sha512(b"Jefe", b"what do ya want for nothing?").to_vec(), hex("164b7a7bfcf819e2e395fbe73b56e0a387bd64222e831fd610270cd7ea2505549758bf75c05a994a6d034f65f8f0e6fdcaeab1a34d4a6b4b636e070a38bce737"));
        // A key longer than the block is hashed first (RFC 4231 case 6).
        assert_eq!(hmac_sha512(&[0xaa; 131], b"Test Using Larger Than Block-Size Key - Hash Key First").to_vec(), hex("80b24263c7c1a3ebb71493c1dd7be8b49b46d1f41b4aeec1121b013783f8f3526b56d037e05f2598bd0fd2215d6a1e5295e64f73f63f0aec8b915a985d786598"));
    }

    #[test]
    fn a_wrong_password_gives_another_key() {
        let (ci, sid) = (b"ci".as_slice(), [9u8; 16]);
        let ya = sample_scalar([3; 32]);
        let share_a = scalar_mult(&ya, &calculate_generator(b"right", ci, &sid));
        let (yb_right, key_right) = respond(b"right", ci, &sid, &share_a, b"", b"", [5; 32]).unwrap();
        let (_, key_wrong) = respond(b"wrong", ci, &sid, &share_a, b"", b"", [5; 32]).unwrap();
        let k = scalar_mult_vfy(&ya, &yb_right).unwrap();
        assert_eq!(isk(&sid, &k, &transcript_ir(&share_a, b"", &yb_right, b"")), key_right);
        assert_ne!(key_right, key_wrong);
        assert!(respond(b"right", ci, &sid, &[0u8; 32], b"", b"", [5; 32]).is_none());
    }
}
