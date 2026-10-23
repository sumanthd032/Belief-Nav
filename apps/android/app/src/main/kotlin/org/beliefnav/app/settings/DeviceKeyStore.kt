package org.beliefnav.app.settings

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import androidx.core.content.edit
import java.security.KeyStore
import java.util.Base64
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * The phone's server key (D-0089), typed in once on the Developer screen. It
 * is encrypted with an AES key that never leaves the Android Keystore and
 * kept in private app storage; it is never logged, shown again or built into
 * the APK (PRIVACY.md). Also holds this install's random device id.
 */
class DeviceKeyStore(
    context: Context,
) {
    private val prefs = context.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun has(): Boolean = prefs.contains(CIPHERTEXT)

    fun save(key: String) {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, secret())
        val ct = cipher.doFinal(key.trim().toByteArray(Charsets.UTF_8))
        prefs.edit {
            putString(IV, b64.encodeToString(cipher.iv))
            putString(CIPHERTEXT, b64.encodeToString(ct))
        }
    }

    /** The key, or null when none is saved or it cannot be decrypted any more. */
    fun read(): String? {
        val iv = prefs.getString(IV, null) ?: return null
        val ct = prefs.getString(CIPHERTEXT, null) ?: return null
        return runCatching {
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, secret(), GCMParameterSpec(TAG_BITS, b64d.decode(iv)))
            String(cipher.doFinal(b64d.decode(ct)), Charsets.UTF_8)
        }.getOrNull()
    }

    fun clear() {
        prefs.edit {
            remove(IV)
            remove(CIPHERTEXT)
        }
    }

    /** A random id for this install, made once; it names no person or hardware. */
    val deviceId: String
        get() =
            prefs.getString(DEVICE_ID, null) ?: UUID.randomUUID().toString().also {
                prefs.edit { putString(DEVICE_ID, it) }
            }

    private fun secret(): SecretKey {
        val ks = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
        gen.init(
            KeyGenParameterSpec
                .Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(KEY_BITS)
                .build(),
        )
        return gen.generateKey()
    }

    private companion object {
        const val FILE = "server_access"
        const val IV = "key_iv"
        const val CIPHERTEXT = "key_ct"
        const val DEVICE_ID = "device_id"
        const val ALIAS = "beliefnav_server_key"
        const val ANDROID_KEYSTORE = "AndroidKeyStore"
        const val TRANSFORMATION = "AES/GCM/NoPadding"
        const val TAG_BITS = 128
        const val KEY_BITS = 256
        val b64: Base64.Encoder = Base64.getEncoder()
        val b64d: Base64.Decoder = Base64.getDecoder()
    }
}
