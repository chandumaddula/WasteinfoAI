package com.wasteinfoai.data.remote

import android.content.Context
import android.content.SharedPreferences
import com.wasteinfoai.data.remote.dto.UserResponse
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Manages authenticated user session and JWT token.
 */
class SessionManager(context: Context) {

    companion object {
        private const val PREFS_NAME = "wasteinfoai_auth_prefs"
        private const val KEY_TOKEN = "jwt_token"
        private const val KEY_USER_ID = "user_id"
        private const val KEY_EMAIL = "user_email"
        private const val KEY_ROLE = "user_role"
        private const val KEY_DISPLAY_NAME = "display_name"
        private const val KEY_CATEGORY = "user_category"
        private const val KEY_PHONE = "user_phone"
        private const val KEY_ADDRESS = "user_address"
        private const val KEY_BIO = "user_bio"
        private const val KEY_PHOTO_PATH = "user_photo_path"
        private const val KEY_SERVER_URL = "server_base_url"
        private const val KEY_OFFLINE_MODE = "offline_mode"
        private const val KEY_LANGUAGE = "app_language"
        const val DEFAULT_SERVER_URL = "http://10.0.2.2:8000/"
        const val DEFAULT_LANGUAGE = "en"
    }

    private val prefs: SharedPreferences = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    private val _tokenState = MutableStateFlow<String?>(prefs.getString(KEY_TOKEN, null))
    val tokenState: StateFlow<String?> = _tokenState.asStateFlow()

    private val _roleState = MutableStateFlow(prefs.getString(KEY_ROLE, "RESIDENT") ?: "RESIDENT")
    val roleState: StateFlow<String> = _roleState.asStateFlow()

    private val _categoryState = MutableStateFlow(prefs.getString(KEY_CATEGORY, "Household recycling") ?: "Household recycling")
    val categoryState: StateFlow<String> = _categoryState.asStateFlow()

    private val _emailState = MutableStateFlow(prefs.getString(KEY_EMAIL, "") ?: "")
    val emailState: StateFlow<String> = _emailState.asStateFlow()

    private val _displayNameState = MutableStateFlow(prefs.getString(KEY_DISPLAY_NAME, "") ?: "")
    val displayNameState: StateFlow<String> = _displayNameState.asStateFlow()

    private val _phoneState = MutableStateFlow(prefs.getString(KEY_PHONE, "") ?: "")
    val phoneState: StateFlow<String> = _phoneState.asStateFlow()

    private val _addressState = MutableStateFlow(prefs.getString(KEY_ADDRESS, "") ?: "")
    val addressState: StateFlow<String> = _addressState.asStateFlow()

    private val _bioState = MutableStateFlow(prefs.getString(KEY_BIO, "") ?: "")
    val bioState: StateFlow<String> = _bioState.asStateFlow()

    private val _photoPathState = MutableStateFlow(prefs.getString(KEY_PHOTO_PATH, null))
    val photoPathState: StateFlow<String?> = _photoPathState.asStateFlow()

    private val _serverUrlState = MutableStateFlow(prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL) ?: DEFAULT_SERVER_URL)
    val serverUrlState: StateFlow<String> = _serverUrlState.asStateFlow()

    private val _isOfflineModeState = MutableStateFlow(prefs.getBoolean(KEY_OFFLINE_MODE, false))
    val isOfflineModeState: StateFlow<Boolean> = _isOfflineModeState.asStateFlow()

    private val _languageState = MutableStateFlow(prefs.getString(KEY_LANGUAGE, DEFAULT_LANGUAGE) ?: DEFAULT_LANGUAGE)
    val languageState: StateFlow<String> = _languageState.asStateFlow()

    val isLoggedIn: Boolean
        get() = !_tokenState.value.isNullOrBlank()

    fun getToken(): String? = prefs.getString(KEY_TOKEN, null)

    fun getRole(): String = prefs.getString(KEY_ROLE, "RESIDENT") ?: "RESIDENT"

    fun getCategory(): String = prefs.getString(KEY_CATEGORY, "Household recycling") ?: "Household recycling"

    fun getUserId(): String? = prefs.getString(KEY_USER_ID, null)

    fun getDisplayName(): String = prefs.getString(KEY_DISPLAY_NAME, "") ?: ""

    fun getPhone(): String = prefs.getString(KEY_PHONE, "") ?: ""

    fun getAddress(): String = prefs.getString(KEY_ADDRESS, "") ?: ""

    fun getBio(): String = prefs.getString(KEY_BIO, "") ?: ""

    fun getPhotoPath(): String? = prefs.getString(KEY_PHOTO_PATH, null)

    fun getServerUrl(): String = prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL) ?: DEFAULT_SERVER_URL

    fun isOfflineMode(): Boolean = prefs.getBoolean(KEY_OFFLINE_MODE, false)

    fun getLanguage(): String = prefs.getString(KEY_LANGUAGE, DEFAULT_LANGUAGE) ?: DEFAULT_LANGUAGE

    fun setLanguage(language: String) {
        val clean = language.trim().lowercase().take(2).ifBlank { DEFAULT_LANGUAGE }
        prefs.edit().putString(KEY_LANGUAGE, clean).apply()
        _languageState.value = clean
    }

    fun setServerUrl(url: String) {
        val formatted = if (url.endsWith("/")) url else "$url/"
        prefs.edit().putString(KEY_SERVER_URL, formatted).apply()
        _serverUrlState.value = formatted
    }

    fun setOfflineMode(enabled: Boolean) {
        prefs.edit().putBoolean(KEY_OFFLINE_MODE, enabled).apply()
        _isOfflineModeState.value = enabled
    }

    fun setCategory(category: String) {
        prefs.edit().putString(KEY_CATEGORY, category).apply()
        _categoryState.value = category
    }

    fun saveSession(token: String, user: UserResponse, category: String? = null) {
        val safeRole = user.role.ifBlank { "RESIDENT" }
        val safeEmail = user.email
        val safeUserId = user.id
        val safeDisplayName = user.displayName ?: user.fullName ?: safeEmail

        val editor = prefs.edit()
            .putString(KEY_TOKEN, token)
            .putString(KEY_USER_ID, safeUserId)
            .putString(KEY_EMAIL, safeEmail)
            .putString(KEY_ROLE, safeRole)
            .putString(KEY_DISPLAY_NAME, safeDisplayName)
        
        if (category != null) {
            editor.putString(KEY_CATEGORY, category)
            _categoryState.value = category
        }
        editor.apply()

        _tokenState.value = token
        _roleState.value = safeRole
        _emailState.value = safeEmail
        _displayNameState.value = safeDisplayName
    }

    fun updateProfile(
        displayName: String,
        email: String,
        phone: String,
        address: String,
        bio: String,
        category: String
    ) {
        val cleanName = displayName.trim()
        val cleanEmail = email.trim()
        val cleanPhone = phone.trim()
        val cleanAddress = address.trim()
        val cleanBio = bio.trim()
        val cleanCategory = category.trim().ifBlank { getCategory() }
        val previousEmail = prefs.getString(KEY_EMAIL, "")?.trim()?.lowercase().orEmpty()

        val editor = prefs.edit()
            .putString(KEY_DISPLAY_NAME, cleanName)
            .putString(KEY_EMAIL, cleanEmail)
            .putString(KEY_PHONE, cleanPhone)
            .putString(KEY_ADDRESS, cleanAddress)
            .putString(KEY_BIO, cleanBio)
            .putString(KEY_CATEGORY, cleanCategory)

        if (previousEmail.isNotBlank() && hasLocalAccount(previousEmail)) {
            val normalizedPrev = normalizeAccountKey(previousEmail)
            editor.putString("local_acc_${previousEmail}_name", cleanName)
            editor.putString("local_acc_${previousEmail}_category", cleanCategory)
            editor.putString("local_acc_${normalizedPrev}_name", cleanName)
            editor.putString("local_acc_${normalizedPrev}_category", cleanCategory)
        }
        editor.apply()

        _displayNameState.value = cleanName
        _emailState.value = cleanEmail
        _phoneState.value = cleanPhone
        _addressState.value = cleanAddress
        _bioState.value = cleanBio
        _categoryState.value = cleanCategory
    }

    fun updateProfilePhoto(photoPath: String?) {
        val oldPath = prefs.getString(KEY_PHOTO_PATH, null)
        if (!oldPath.isNullOrBlank() && oldPath != photoPath) {
            runCatching { java.io.File(oldPath).delete() }
        }
        val editor = prefs.edit()
        if (photoPath.isNullOrBlank()) {
            editor.remove(KEY_PHOTO_PATH)
        } else {
            editor.putString(KEY_PHOTO_PATH, photoPath)
        }
        editor.apply()
        _photoPathState.value = photoPath?.takeIf { it.isNotBlank() }
    }

    fun clearProfileDetails() {
        val oldPath = prefs.getString(KEY_PHOTO_PATH, null)
        if (!oldPath.isNullOrBlank()) {
            runCatching { java.io.File(oldPath).delete() }
        }
        prefs.edit()
            .remove(KEY_DISPLAY_NAME)
            .remove(KEY_PHONE)
            .remove(KEY_ADDRESS)
            .remove(KEY_BIO)
            .remove(KEY_PHOTO_PATH)
            .apply()

        _displayNameState.value = ""
        _phoneState.value = ""
        _addressState.value = ""
        _bioState.value = ""
        _photoPathState.value = null
    }

    fun registerLocalAccount(email: String, password: String?, fullName: String?, category: String, role: String) {
        val cleanEmail = email.trim().lowercase()
        val normalized = normalizeAccountKey(cleanEmail)
        prefs.edit()
            .putString("local_acc_${cleanEmail}_pwd", password ?: "")
            .putString("local_acc_${cleanEmail}_name", fullName ?: cleanEmail.substringBefore("@"))
            .putString("local_acc_${cleanEmail}_category", category)
            .putString("local_acc_${cleanEmail}_role", role)
            .putString("local_acc_${normalized}_pwd", password ?: "")
            .putString("local_acc_${normalized}_name", fullName ?: cleanEmail.substringBefore("@"))
            .putString("local_acc_${normalized}_category", category)
            .putString("local_acc_${normalized}_role", role)
            .apply()
    }

    private fun normalizeAccountKey(identifier: String): String {
        val clean = identifier.trim().lowercase()
        val sanitized = clean.replace(Regex("[^a-z0-9._%+-]"), "_")
        return if (clean.contains("@")) clean else "$sanitized@offline.local"
    }

    fun hasLocalAccount(email: String): Boolean {
        val cleanEmail = email.trim().lowercase()
        val normalized = normalizeAccountKey(cleanEmail)
        return prefs.contains("local_acc_${cleanEmail}_pwd") || prefs.contains("local_acc_${normalized}_pwd")
    }

    fun verifyLocalAccount(email: String, password: String?): Boolean {
        val cleanEmail = email.trim().lowercase()
        val normalized = normalizeAccountKey(cleanEmail)
        val storedPwd = prefs.getString("local_acc_${cleanEmail}_pwd", null)
            ?: prefs.getString("local_acc_${normalized}_pwd", null)
            ?: return false
        val inputPwd = password ?: ""
        return storedPwd == inputPwd
    }

    fun getLocalAccountCategory(email: String): String? {
        val cleanEmail = email.trim().lowercase()
        val normalized = normalizeAccountKey(cleanEmail)
        return prefs.getString("local_acc_${cleanEmail}_category", null)
            ?: prefs.getString("local_acc_${normalized}_category", null)
    }

    fun getLocalAccountRole(email: String): String? {
        val cleanEmail = email.trim().lowercase()
        val normalized = normalizeAccountKey(cleanEmail)
        return prefs.getString("local_acc_${cleanEmail}_role", null)
            ?: prefs.getString("local_acc_${normalized}_role", null)
    }

    fun saveLocalSession(email: String, category: String, role: String) {
        val cleanEmail = email.trim().lowercase()
        val savedName = prefs.getString("local_acc_${cleanEmail}_name", null)
        val displayName = savedName ?: email.substringBefore("@").replaceFirstChar { it.uppercase() }
        val localUser = UserResponse(
            id = "local_${System.currentTimeMillis()}",
            email = email.ifBlank { "guest@wasteinfo.ai" },
            role = role,
            fullName = displayName,
            displayName = displayName,
            isActive = true
        )
        saveSession(
            token = "local_token_${System.currentTimeMillis()}",
            user = localUser,
            category = category
        )
    }

    fun setDevRoleOverride(role: String) {
        prefs.edit().putString(KEY_ROLE, role).apply()
        _roleState.value = role
    }

    fun clearSession() {
        val oldPath = prefs.getString(KEY_PHOTO_PATH, null)
        if (!oldPath.isNullOrBlank()) {
            runCatching { java.io.File(oldPath).delete() }
        }
        prefs.edit()
            .remove(KEY_TOKEN)
            .remove(KEY_USER_ID)
            .remove(KEY_EMAIL)
            .remove(KEY_ROLE)
            .remove(KEY_DISPLAY_NAME)
            .remove(KEY_CATEGORY)
            .remove(KEY_PHONE)
            .remove(KEY_ADDRESS)
            .remove(KEY_BIO)
            .remove(KEY_PHOTO_PATH)
            .apply()
        _tokenState.value = null
        _roleState.value = "RESIDENT"
        _categoryState.value = "Household recycling"
        _emailState.value = ""
        _displayNameState.value = ""
        _phoneState.value = ""
        _addressState.value = ""
        _bioState.value = ""
        _photoPathState.value = null
    }
}
