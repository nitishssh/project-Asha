package com.asha.voicecopilot.storage

import android.content.Context
import androidx.room.Room
import net.sqlcipher.database.SupportFactory

object EncryptedDatabaseFactory {

    private const val DATABASE_NAME = "asha_voice_copilot.db"

    fun create(
        context: Context,
        keyManager: AndroidKeyStoreKeyManager = AndroidKeyStoreKeyManager()
    ): AshaLocalDatabase {
        return keyManager.withDatabasePassphrase(context.noBackupFilesDir) { passphrase ->
            // SupportFactory copies the passphrase internally; AndroidKeyStoreKeyManager zeros it on return.
            val factory = SupportFactory(passphrase)
            Room.databaseBuilder(
                context.applicationContext,
                AshaLocalDatabase::class.java,
                DATABASE_NAME
            )
                .openHelperFactory(factory)
                .build()
        }
    }
}
